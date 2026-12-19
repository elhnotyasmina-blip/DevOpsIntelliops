<?php

namespace Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditChain;
use App\Shared\Audit\AuditChainProblem;
use App\Shared\Audit\AuditRecord;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Route;
use Tests\Concerns\InteractsWithAuditTable;
use Tests\Fakes\FakeAuditChain;
use Tests\TestCase;

/**
 * Consultation du journal d'audit : administrateur uniquement, lecture seule,
 * et l'administrateur est trace lui aussi (AUDIT_VIEWED).
 */
class AuditLogApiTest extends TestCase
{
    use InteractsWithAuditTable;
    use RefreshDatabase;

    private const LOGS = '/api/v1/audit/logs';

    private const ACCESS_LOGS = '/api/v1/audit/access-logs';

    private const VERIFY = '/api/v1/audit/verify';

    // ------------------------------------------------------------------ acces

    public function test_a_guest_cannot_read_the_journal(): void
    {
        $this->getJson(self::LOGS)->assertUnauthorized();
        $this->getJson(self::LOGS.'/1')->assertUnauthorized();
        $this->getJson(self::ACCESS_LOGS)->assertUnauthorized();
        $this->getJson(self::VERIFY)->assertUnauthorized();
    }

    public function test_only_the_admin_can_read_the_journal(): void
    {
        foreach (Role::responsibles() as $role) {
            $user = User::factory()->role($role)->create();

            $this->actingAs($user, 'web')->getJson(self::LOGS)->assertForbidden();
            $this->actingAs($user, 'web')->getJson(self::LOGS.'/1')->assertForbidden();
            $this->actingAs($user, 'web')->getJson(self::ACCESS_LOGS)->assertForbidden();
            $this->actingAs($user, 'web')->getJson(self::VERIFY)->assertForbidden();
        }

        $withoutRole = User::factory()->create(['role' => null]);
        $this->actingAs($withoutRole, 'web')->getJson(self::LOGS)->assertForbidden();

        // Un refus ne revele rien et n'est pas une consultation
        $this->audit->assertNotRecorded(AuditAction::AuditViewed);
    }

    public function test_the_journal_has_no_write_route(): void
    {
        $methods = [];
        foreach (Route::getRoutes()->getRoutes() as $route) {
            if (str_starts_with($route->uri(), 'api/v1/audit')) {
                $methods = [...$methods, ...$route->methods()];
            }
        }

        $this->assertNotEmpty($methods);
        $this->assertSame([], array_values(array_diff(array_unique($methods), ['GET', 'HEAD'])));

        $admin = $this->admin();
        foreach (['postJson', 'putJson', 'patchJson', 'deleteJson'] as $method) {
            $this->actingAs($admin, 'web')->{$method}(self::LOGS)->assertStatus(405);
            $this->actingAs($admin, 'web')->{$method}(self::LOGS.'/1')->assertStatus(405);
            $this->actingAs($admin, 'web')->{$method}(self::ACCESS_LOGS)->assertStatus(405);
        }
    }

    // ------------------------------------------------------------------ liste

    public function test_the_admin_reads_the_journal_newest_first(): void
    {
        $admin = $this->admin();
        $actor = User::factory()->role(Role::Devops)->create(['name' => 'Fatine Bendiher', 'email' => 'fatine@intelliops.local']);

        $this->insertAuditRow([
            'actor_type' => 'USER', 'actor_id' => (string) $actor->id,
            'action' => 'USER_LOGIN_SUCCEEDED', 'subject_type' => 'USER', 'subject_id' => (string) $actor->id,
            'ip' => '41.250.10.7',
        ]);

        $agentRow = $this->insertAuditRow([
            'actor_type' => 'AGENT', 'actor_id' => 'intelliops-agent-analysis',
            'action' => 'AGENT_SCOPE_DENIED',
            'details' => ['required_scope' => 'events:write', 'trace_id' => 'trace-42'],
        ]);

        $occurredAt = Carbon::parse(
            DB::table('audit.audit_logs')
                ->where('id', $agentRow)
                ->value('occurred_at')
        )->utc()->format('Y-m-d\TH:i:s\Z');

        $response = $this->actingAs($admin, 'web')->getJson(self::LOGS)->assertOk();

        $response->assertJsonCount(2, 'data')
            ->assertJsonPath('data.0.id', $agentRow)
            ->assertJsonPath('data.0.occurred_at', $occurredAt)
            ->assertJsonPath('data.0.actor', [
                'type' => 'AGENT', 'id' => 'intelliops-agent-analysis', 'name' => null, 'email' => null, 'role' => null,
            ])
            ->assertJsonPath('data.0.subject', null)
            ->assertJsonPath('data.0.details.required_scope', 'events:write')
            ->assertJsonPath('data.0.details.trace_id', 'trace-42')
            ->assertJsonCount(2, 'data.0.details')
            ->assertJsonPath('data.1.actor', [
                'type' => 'USER', 'id' => (string) $actor->id, 'name' => 'Fatine Bendiher',
                'email' => 'fatine@intelliops.local', 'role' => 'DEVOPS',
            ])
            ->assertJsonPath('data.1.action', 'USER_LOGIN_SUCCEEDED')
            ->assertJsonPath('data.1.subject', ['type' => 'USER', 'id' => (string) $actor->id])
            ->assertJsonPath('data.1.ip', '41.250.10.7')
            ->assertJsonPath('meta.per_page', 50)
            ->assertJsonPath('meta.next_cursor', null);

        // Les colonnes de chainage ne sont pas exposees
        $response->assertJsonMissingPath('data.0.hash')->assertJsonMissingPath('data.0.prev_hash');
    }

    public function test_empty_details_are_a_json_object_and_deleted_users_have_no_name(): void
    {
        $this->insertAuditRow(['actor_type' => 'USER', 'actor_id' => '9999']);

        $response = $this->actingAs($this->admin(), 'web')->getJson(self::LOGS)->assertOk();

        $this->assertStringContainsString('"details":{}', (string) $response->getContent());
        $response->assertJsonPath('data.0.actor', ['type' => 'USER', 'id' => '9999', 'name' => null, 'email' => null, 'role' => null]);
    }

    public function test_an_empty_object_inside_details_stays_an_object(): void
    {
        // Recherche sans filtre tracee : {"filters": {}}, jamais {"filters": []}
        $this->insertAuditRow(['action' => 'AUDIT_VIEWED', 'details' => '{"filters": {}, "items": []}']);

        $response = $this->actingAs($this->admin(), 'web')->getJson(self::ACCESS_LOGS)->assertOk();

        $details = json_decode(
            (string) $response->getContent(),
            false,
            512,
            JSON_THROW_ON_ERROR
        )->data[0]->details;

        $this->assertIsObject($details);
        $this->assertIsObject($details->filters);
        $this->assertSame([], get_object_vars($details->filters));
        $this->assertSame([], $details->items);
    }

    public function test_filters(): void
    {
        $login = $this->insertAuditRow([
            'action' => 'USER_LOGIN_FAILED',
            'actor_type' => 'USER',
            'details' => ['email' => 'a@example.com'],
        ]);

        $agent = $this->insertAuditRow([
            'action' => 'AGENT_SCOPE_DENIED',
            'actor_type' => 'AGENT',
            'actor_id' => 'intelliops-orchestrator',
            'details' => ['trace_id' => 'trace-abc'],
        ]);

        $user = $this->insertAuditRow([
            'action' => 'USER_LOGOUT',
            'actor_type' => 'USER',
            'actor_id' => '5',
            'subject_type' => 'USER',
            'subject_id' => '5',
        ]);

        $occurredAt = Carbon::parse(
            DB::table('audit.audit_logs')
                ->where('id', $agent)
                ->value('occurred_at')
        )->utc();

        $before = $occurredAt->copy()->subMinute();
        $after = $occurredAt->copy()->addMinute();

        $admin = $this->admin();

        $ids = fn (string $query): array => array_column(
            $this->actingAs($admin, 'web')->getJson(self::LOGS.'?'.$query)->assertOk()->json('data'), 'id');

        $this->assertSame([$login], $ids('action=USER_LOGIN_FAILED'));
        $this->assertSame([$agent], $ids('actor_type=AGENT'));
        $this->assertSame([$agent], $ids('actor_id=intelliops-orchestrator'));
        $this->assertSame([$user], $ids('subject_type=USER&subject_id=5'));
        $this->assertSame([$agent], $ids('trace_id=trace-abc'));

        // PostgreSQL impose la date du debut de transaction.
        $all = [$user, $agent, $login];

        $this->assertSame($all, $ids('from='.urlencode($before->toIso8601String())));
        $this->assertSame([], $ids('from='.urlencode($after->toIso8601String())));

        $this->assertSame($all, $ids('to='.urlencode($after->toIso8601String())));
        $this->assertSame([], $ids('to='.urlencode($before->toIso8601String())));

        $this->assertSame($all, $ids(
            'from='.urlencode($before->toIso8601String())
            .'&to='.urlencode($after->toIso8601String())
        ));

        // Heure locale (UTC+1) convertie en UTC
        $this->assertSame($all, $ids(
            'from='.urlencode(
                $before->copy()->setTimezone('+01:00')->toIso8601String()
            )
        ));

        $this->assertSame([], $ids(
            'from='.urlencode(
                $after->copy()->setTimezone('+01:00')->toIso8601String()
            )
        ));
    }

    public function test_invalid_filters_are_refused(): void
    {
        $admin = $this->admin();

        foreach ([
            'action=approval.approved',     // format refuse : valeurs en MAJUSCULES
            'actor_type=user',
            'subject_type=PIZZA',
            'from=hier',
            'from=2026-12-02&to=2026-12-01',
            'per_page=0',
            'per_page=101',
            'actor_role=admin',
            'actor_role=PIZZA',
            'search='.str_repeat('a', 256),
            'search=a%00b',
        ] as $query) {
            $this->actingAs($admin, 'web')->getJson(self::LOGS.'?'.$query)->assertUnprocessable();
            $this->actingAs($admin, 'web')->getJson(self::ACCESS_LOGS.'?'.$query)->assertUnprocessable();
        }

        $this->audit->assertNotRecorded(AuditAction::AuditViewed);
    }

    public function test_pages_follow_each_other_with_a_cursor(): void
    {
        $ids = [];
        foreach (range(1, 5) as $i) {
            $ids[] = $this->insertAuditRow();
        }

        $admin = $this->admin();

        $first = $this->actingAs($admin, 'web')->getJson(self::LOGS.'?per_page=2')->assertOk();
        $second = $this->actingAs($admin, 'web')
            ->getJson(self::LOGS.'?per_page=2&cursor='.$first->json('meta.next_cursor'))->assertOk();
        $third = $this->actingAs($admin, 'web')
            ->getJson(self::LOGS.'?per_page=2&cursor='.$second->json('meta.next_cursor'))->assertOk();

        $this->assertSame([$ids[4], $ids[3]], array_column($first->json('data'), 'id'));
        $this->assertSame([$ids[2], $ids[1]], array_column($second->json('data'), 'id'));
        $this->assertSame([$ids[0]], array_column($third->json('data'), 'id'));
        $this->assertNull($third->json('meta.next_cursor'));
        $this->assertNotNull($second->json('meta.prev_cursor'));
    }

    public function test_search_by_name_or_email_of_the_actor(): void
    {
        $rania = User::factory()->role(Role::Backend)->create(['name' => 'Rania Alaoui', 'email' => 'rania@intelliops.local']);
        $douae = User::factory()->role(Role::Frontend)->create(['name' => 'Douae', 'email' => 'douae@example.com']);
        $percent = User::factory()->role(Role::Security)->create(['name' => 'Taux 100%', 'email' => 'taux@example.com']);

        $raniaRow = $this->insertAuditRow(['actor_type' => 'USER', 'actor_id' => (string) $rania->id]);
        $douaeRow = $this->insertAuditRow(['actor_type' => 'USER', 'actor_id' => (string) $douae->id]);
        $percentRow = $this->insertAuditRow(['actor_type' => 'USER', 'actor_id' => (string) $percent->id]);
        // Un agent dont l'identifiant ressemble au numero d'un utilisateur n'est jamais trouve
        $this->insertAuditRow(['actor_type' => 'AGENT', 'actor_id' => (string) $rania->id]);

        $admin = $this->admin();
        $ids = fn (string $query): array => array_column(
            $this->actingAs($admin, 'web')->getJson(self::LOGS.'?'.$query)->assertOk()->json('data'), 'id');

        $this->assertSame([$raniaRow], $ids('search=rania'));
        $this->assertSame([$raniaRow], $ids('search=ALAOUI'));                // sans tenir compte des majuscules
        $this->assertSame([$raniaRow], $ids('search=%40intelliops'));         // une partie de l'email
        $this->assertSame([$percentRow, $douaeRow], $ids('search=example.com'));
        $this->assertSame([$percentRow], $ids('search=100%25'));              // % cherche tel quel
        $this->assertSame([], $ids('search=personne'));
        $this->assertSame([], $ids('search=rania&actor_type=AGENT'));        // combinable avec les autres filtres
    }

    public function test_filter_by_the_current_role_of_the_actor(): void
    {
        $security = User::factory()->role(Role::Security)->create(['name' => 'Equipe Securite']);
        $otherSecurity = User::factory()->role(Role::Security)->create(['name' => 'Autre']);
        $backend = User::factory()->role(Role::Backend)->create(['name' => 'Equipe Backend']);

        $securityRow = $this->insertAuditRow(['actor_type' => 'USER', 'actor_id' => (string) $security->id]);
        $otherRow = $this->insertAuditRow(['actor_type' => 'USER', 'actor_id' => (string) $otherSecurity->id]);
        $this->insertAuditRow(['actor_type' => 'USER', 'actor_id' => (string) $backend->id]);

        $admin = $this->admin();
        $ids = fn (string $query): array => array_column(
            $this->actingAs($admin, 'web')->getJson(self::LOGS.'?'.$query)->assertOk()->json('data'), 'id');

        $this->assertSame([$otherRow, $securityRow], $ids('actor_role=SECURITY'));
        $this->assertSame([$securityRow], $ids('actor_role=SECURITY&search=equipe'));
        $this->assertSame([], $ids('actor_role=AI'));
    }

    // ------------------------------------------------------------------ consultations a part

    public function test_consultations_of_the_journal_are_listed_apart(): void
    {
        $admin = $this->admin();

        $appRow = $this->insertAuditRow(['action' => 'USER_LOGOUT']);
        $viewRow = $this->insertAuditRow([
            'action' => 'AUDIT_VIEWED', 'actor_type' => 'USER', 'actor_id' => (string) $admin->id,
            'details' => ['filters' => ['action' => 'USER_LOGOUT']],
        ]);

        $logs = $this->actingAs($admin, 'web')->getJson(self::LOGS)->assertOk();
        $this->assertSame([$appRow], array_column($logs->json('data'), 'id'));

        $access = $this->actingAs($admin, 'web')->getJson(self::ACCESS_LOGS)->assertOk();
        $this->assertSame([$viewRow], array_column($access->json('data'), 'id'));
        $access->assertJsonPath('data.0.actor.email', $admin->email)
            ->assertJsonPath('data.0.actor.role', 'ADMIN');

        // Memes filtres et meme recherche sur les deux vues
        $this->assertSame([], array_column(
            $this->actingAs($admin, 'web')->getJson(self::LOGS.'?action=AUDIT_VIEWED')->assertOk()->json('data'), 'id'));
        $this->assertSame([$viewRow], array_column(
            $this->actingAs($admin, 'web')->getJson(self::ACCESS_LOGS.'?actor_role=ADMIN')->assertOk()->json('data'), 'id'));
        $this->assertSame([], array_column(
            $this->actingAs($admin, 'web')->getJson(self::ACCESS_LOGS.'?action=USER_LOGOUT')->assertOk()->json('data'), 'id'));

        // Une consultation reste ouvrable en detail
        $this->actingAs($admin, 'web')->getJson(self::LOGS."/{$viewRow}")->assertOk()
            ->assertJsonPath('data.action', 'AUDIT_VIEWED');
    }

    public function test_reading_the_consultations_is_recorded_too(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin, 'web')->getJson(self::ACCESS_LOGS.'?search=fatine')->assertOk();

        $record = $this->audit->assertRecorded(AuditAction::AuditViewed);
        $this->assertSame((string) $admin->id, $record->actorId);
        $this->assertEquals(['view' => 'access_logs', 'filters' => (object) ['search' => 'fatine']], $record->details);

        $this->audit->failNextWrites();
        $this->actingAs($admin, 'web')->getJson(self::ACCESS_LOGS)
            ->assertServerError()
            ->assertJsonMissingPath('data');
    }

    // ------------------------------------------------------------------ trace de la consultation

    public function test_a_search_is_recorded_once_with_its_filters_but_not_the_next_pages(): void
    {
        foreach (range(1, 3) as $i) {
            $this->insertAuditRow(['action' => 'USER_LOGIN_FAILED', 'actor_type' => 'USER']);
        }

        $admin = $this->admin();

        $first = $this->actingAs($admin, 'web')
            ->getJson(self::LOGS.'?action=USER_LOGIN_FAILED&per_page=1')->assertOk();
        $this->actingAs($admin, 'web')
            ->getJson(self::LOGS.'?action=USER_LOGIN_FAILED&per_page=1&cursor='.$first->json('meta.next_cursor'))
            ->assertOk();

        $record = $this->audit->assertRecorded(AuditAction::AuditViewed);
        $this->assertSame(ActorType::User, $record->actorType);
        $this->assertSame((string) $admin->id, $record->actorId);
        $this->assertEquals(['filters' => (object) ['action' => 'USER_LOGIN_FAILED']], $record->details);
    }

    public function test_no_consultation_without_a_trace(): void
    {
        $this->insertAuditRow();
        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')->getJson(self::LOGS)
            ->assertServerError()
            ->assertJsonMissingPath('data');
    }

    // ------------------------------------------------------------------ une ligne

    public function test_the_admin_opens_one_line(): void
    {
        $id = $this->insertAuditRow(['action' => 'USER_LOGOUT', 'actor_type' => 'USER', 'actor_id' => '3']);
        $admin = $this->admin();

        $this->actingAs($admin, 'web')->getJson(self::LOGS."/{$id}")
            ->assertOk()
            ->assertJsonPath('data.id', $id)
            ->assertJsonPath('data.action', 'USER_LOGOUT');

        $this->audit->assertRecorded(AuditAction::AuditViewed,
            fn (AuditRecord $record): bool => $record->details === ['log_id' => $id]
                && $record->actorId === (string) $admin->id);
    }

    public function test_an_unknown_line_is_not_found(): void
    {
        $this->actingAs($this->admin(), 'web')->getJson(self::LOGS.'/999')->assertNotFound();
        $this->actingAs($this->admin(), 'web')->getJson(self::LOGS.'/abc')->assertNotFound();

        $this->audit->assertNotRecorded(AuditAction::AuditViewed);
    }

    // ------------------------------------------------------------------ verification

    public function test_an_intact_journal(): void
    {
        $this->app->instance(AuditChain::class, new FakeAuditChain([], 42));

        $this->actingAs($this->admin(), 'web')->getJson(self::VERIFY)
            ->assertOk()
            ->assertJsonPath('status', 'INTACT')
            ->assertJsonPath('checked_rows', 42)
            ->assertJsonPath('problems', []);
    }

    public function test_an_altered_journal_lists_its_problems(): void
    {
        $this->app->instance(AuditChain::class, new FakeAuditChain([
            ['id' => 12, 'problem' => AuditChainProblem::ContentModified],
            ['id' => 13, 'problem' => AuditChainProblem::ChainBroken],
        ], 42));

        $response = $this->actingAs($this->admin(), 'web')->getJson(self::VERIFY)->assertOk();

        $response->assertJsonPath('status', 'ALTERED')
            ->assertJsonPath('problems', [
                ['id' => 12, 'problem' => 'CONTENT_MODIFIED'],
                ['id' => 13, 'problem' => 'CHAIN_BROKEN'],
            ]);

        $this->assertMatchesRegularExpression('/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/', $response->json('checked_at'));
    }

    private function admin(): User
    {
        return User::factory()->role(Role::Admin)->create();
    }
}
