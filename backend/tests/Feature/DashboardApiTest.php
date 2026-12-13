<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Models\Event;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

class DashboardApiTest extends TestCase
{
    use RefreshDatabase;

    private const DASHBOARD = '/api/v1/dashboard';

    private const HEALTH = '/api/v1/dashboard/health';

    private const STATUS_URL = 'http://agents-api:8080/status';

    protected function setUp(): void
    {
        parent::setUp();

        config([
            'services.agents.api_url' => 'http://agents-api:8080',
            'services.agents.status_path' => '/status',
        ]);

        Http::preventStrayRequests();
    }

    private function actingAsUser(User $user): static
    {
        $this->app['auth']->forgetGuards();

        return $this->actingAs($user, 'web');
    }

    public function test_guests_cannot_access_dashboard_endpoints(): void
    {
        $this->getJson(self::DASHBOARD)->assertUnauthorized();
        $this->getJson(self::HEALTH)->assertUnauthorized();

        Http::assertNothingSent();
    }

    public function test_users_without_role_are_forbidden(): void
    {
        $user = User::factory()->create();

        $this->actingAsUser($user)->getJson(self::DASHBOARD)->assertForbidden();
        $this->actingAsUser($user)->getJson(self::HEALTH)->assertForbidden();

        Http::assertNothingSent();
    }

    public function test_inactive_and_pending_accounts_are_denied(): void
    {
        $users = [
            User::factory()->role(Role::Admin)->inactive()->create(),
            User::factory()->role(Role::Admin)->pending()->create(),
        ];

        foreach ($users as $user) {
            $this->actingAsUser($user)->getJson(self::DASHBOARD)->assertUnauthorized();
            $this->actingAsUser($user)->getJson(self::HEALTH)->assertUnauthorized();
        }

        Http::assertNothingSent();
    }

    public function test_admin_receives_global_statistics_without_calling_agents(): void
    {
        $this->travelTo(Carbon::parse('2026-12-13 12:00:00', 'UTC'));

        Event::factory()->create(['status' => EventStatus::Analyzed]);
        Incident::factory()->create(['type' => IncidentType::Backend]);
        Incident::factory()->create(['type' => IncidentType::Frontend]);

        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAsUser($admin)
            ->getJson(self::DASHBOARD)
            ->assertOk()
            ->assertJsonPath('data.kpis.events_processed', 1)
            ->assertJsonPath('data.kpis.active_incidents', 2)
            ->assertJsonCount(7, 'data.event_activity')
            ->assertJsonPath('data.event_activity.0.date', '2026-12-07')
            ->assertJsonPath('data.event_activity.6.date', '2026-12-13')
            ->assertJsonPath('data.event_activity.6.count', 1)
            ->assertJsonCount(2, 'data.recent_incidents')
            ->assertJsonStructure([
                'data' => [
                    'kpis' => [
                        'events_processed',
                        'active_incidents',
                        'critical_incidents',
                        'pending_approvals',
                        'oldest_approval_minutes',
                    ],
                    'event_activity',
                    'incident_severity',
                    'recent_incidents',
                    'pending_approvals',
                    'recent_notifications',
                ],
            ]);

        Http::assertNothingSent();
    }

    public function test_non_admin_roles_cannot_read_global_events_or_health(): void
    {
        Event::factory()->create(['status' => EventStatus::Analyzed]);

        foreach (Role::responsibles() as $role) {
            $user = User::factory()->role($role)->create();

            $this->actingAsUser($user)
                ->getJson(self::DASHBOARD)
                ->assertOk()
                ->assertJsonPath('data.kpis.events_processed', null)
                ->assertJsonPath('data.event_activity', null);

            $this->actingAsUser($user)
                ->getJson(self::HEALTH)
                ->assertForbidden();
        }

        Http::assertNothingSent();
    }

    public function test_backend_user_only_receives_backend_incidents(): void
    {
        $own = Incident::factory()->create(['type' => IncidentType::Backend]);
        Incident::factory()->create(['type' => IncidentType::Frontend]);

        $backend = User::factory()->role(Role::Backend)->create();

        $this->actingAsUser($backend)
            ->getJson(self::DASHBOARD)
            ->assertOk()
            ->assertJsonPath('data.kpis.active_incidents', 1)
            ->assertJsonCount(1, 'data.recent_incidents')
            ->assertJsonPath('data.recent_incidents.0.id', $own->id);
    }

    public function test_health_returns_validated_agents_status(): void
    {
        Http::fake([
            self::STATUS_URL => Http::response([
                'schema_version' => '1.0',
                'version' => '0.1.0',
                'llm' => [
                    'provider' => 'ollama',
                    'model' => 'llama3.1:8b',
                    'api_key' => 'secret-not-for-dashboard',
                ],
                'available_providers' => ['OLLAMA'],
                'thresholds' => [
                    'confidence' => 0.7,
                    'similarity' => null,
                    'dedup_window_minutes' => null,
                ],
            ]),
        ]);

        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAsUser($admin)
            ->getJson(self::HEALTH)
            ->assertOk()
            ->assertJsonPath('data.agents.status', 'ONLINE')
            ->assertJsonPath('data.agents.version', '0.1.0')
            ->assertJsonPath('data.agents.llm.provider', 'ollama')
            ->assertJsonPath('data.agents.llm.model', 'llama3.1:8b')
            ->assertJsonMissingPath('data.agents.llm.api_key')
            ->assertJsonStructure(['data' => ['checked_at']]);

        Http::assertSentCount(1);
    }

    public function test_unreachable_agents_do_not_break_health_or_dashboard(): void
    {
        $attempts = 0;

        Http::fake([
            self::STATUS_URL => function () use (&$attempts) {
                $attempts++;

                throw new ConnectionException('timeout');
            },
        ]);

        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAsUser($admin)
            ->getJson(self::HEALTH)
            ->assertOk()
            ->assertJsonPath('data.agents.status', 'OFFLINE')
            ->assertJsonPath('data.agents.version', null)
            ->assertJsonPath('data.agents.llm', null);

        $this->actingAsUser($admin)->getJson(self::DASHBOARD)->assertOk();

        $this->assertSame(1, $attempts);
    }

    public function test_invalid_agents_response_is_not_exposed(): void
    {
        Http::fake([
            self::STATUS_URL => Http::response(['schema_version' => '2.0']),
        ]);

        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAsUser($admin)
            ->getJson(self::HEALTH)
            ->assertOk()
            ->assertJsonPath('data.agents.status', 'INVALID')
            ->assertJsonPath('data.agents.version', null)
            ->assertJsonPath('data.agents.llm', null);
    }

    public function test_dashboard_endpoints_are_read_only(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        foreach ([self::DASHBOARD, self::HEALTH] as $endpoint) {
            foreach (['postJson', 'putJson', 'patchJson', 'deleteJson'] as $method) {
                $this->actingAsUser($admin)->{$method}($endpoint)->assertStatus(405);
            }
        }

        Http::assertNothingSent();
    }
}
