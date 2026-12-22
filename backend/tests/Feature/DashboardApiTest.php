<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Models\Event;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

class DashboardApiTest extends TestCase
{
    use RefreshDatabase;

    private const DASHBOARD = '/api/v1/dashboard';

    private const HEALTH = '/api/v1/dashboard/health';

    protected function setUp(): void
    {
        parent::setUp();

        Http::preventStrayRequests();
    }

    private function actingAsUser(User $user): static
    {
        $this->app['auth']->forgetGuards();

        return $this->actingAs($user, 'web');
    }

    public function test_guests_cannot_access_dashboard(): void
    {
        $this->getJson(self::DASHBOARD)->assertUnauthorized();

        Http::assertNothingSent();
    }

    public function test_users_without_role_are_forbidden(): void
    {
        $user = User::factory()->create();

        $this->actingAsUser($user)
            ->getJson(self::DASHBOARD)
            ->assertForbidden();

        Http::assertNothingSent();
    }

    public function test_inactive_and_pending_accounts_are_denied(): void
    {
        $users = [
            User::factory()->role(Role::Admin)->inactive()->create(),
            User::factory()->role(Role::Admin)->pending()->create(),
        ];

        foreach ($users as $user) {
            $this->actingAsUser($user)
                ->getJson(self::DASHBOARD)
                ->assertUnauthorized();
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

    public function test_non_admin_roles_cannot_read_global_events(): void
    {
        Event::factory()->create(['status' => EventStatus::Analyzed]);

        foreach (Role::responsibles() as $role) {
            $user = User::factory()->role($role)->create();

            $this->actingAsUser($user)
                ->getJson(self::DASHBOARD)
                ->assertOk()
                ->assertJsonPath('data.kpis.events_processed', null)
                ->assertJsonPath('data.event_activity', null);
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

    public function test_health_endpoint_is_not_exposed(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAsUser($admin)
            ->getJson(self::HEALTH)
            ->assertNotFound();

        Http::assertNothingSent();
    }

    public function test_dashboard_endpoints_are_read_only(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        foreach (['postJson', 'putJson', 'patchJson', 'deleteJson'] as $method) {
            $this->actingAsUser($admin)
                ->{$method}(self::DASHBOARD)
                ->assertStatus(405);
        }

        Http::assertNothingSent();
    }
}
