<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\AnalysisMethod;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Analysis;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Testing\TestResponse;
use Tests\TestCase;

/**
 * Page Incidents : liste par espace, compteurs, detail, et changement de statut par un humain.
 */
class IncidentApiTest extends TestCase
{
    use RefreshDatabase;

    private const URL = '/api/v1/incidents';

    // ------------------------------------------------------------------ acces

    public function test_a_guest_cannot_read_incidents(): void
    {
        $incident = Incident::factory()->create();

        $this->getJson(self::URL)->assertUnauthorized();
        $this->getJson(self::URL.'/summary')->assertUnauthorized();
        $this->getJson(self::URL.'/'.$incident->id)->assertUnauthorized();
        $this->patchJson(self::URL.'/'.$incident->id.'/status', ['status' => 'ACKNOWLEDGED'])->assertUnauthorized();
    }

    public function test_a_user_without_role_cannot_read_incidents(): void
    {
        $incident = Incident::factory()->create();
        $this->signIn(User::factory()->create(['role' => null]));

        $this->getJson(self::URL)->assertForbidden();
        $this->getJson(self::URL.'/summary')->assertForbidden();
        $this->getJson(self::URL.'/'.$incident->id)->assertForbidden();
        $this->patchJson(self::URL.'/'.$incident->id.'/status', ['status' => 'ACKNOWLEDGED'])->assertForbidden();

        $this->assertSame(IncidentStatus::Open, $incident->fresh()?->status);
    }

    // ------------------------------------------------------------------ liste

    public function test_each_member_sees_only_the_incidents_of_its_space(): void
    {
        $vulnerability = Incident::factory()->create(['type' => IncidentType::Vulnerability]);
        $backend = Incident::factory()->create(['type' => IncidentType::Backend]);

        $this->signIn($this->member(Role::Security));
        $this->assertSame([$vulnerability->id], $this->ids(''));

        $this->signIn($this->member(Role::Backend));
        $this->assertSame([$backend->id], $this->ids(''));

        $this->signIn($this->member(Role::Admin));
        $this->assertEqualsCanonicalizing([$vulnerability->id, $backend->id], $this->ids(''));
    }

    public function test_a_line_of_the_list(): void
    {
        $incident = Incident::factory()->create([
            'title' => 'CVE-2026-21962 base image',
            'type' => IncidentType::Vulnerability,
            'severity' => Severity::High,
            'component' => 'auth-service',
            'environment' => Environment::Production,
            'first_seen_at' => '2026-12-18 09:00:00',
            'last_seen_at' => '2026-12-18 09:30:00',
        ]);
        $this->linkEvents($incident, SourceType::Trivy, 2);
        $this->linkEvents($incident, SourceType::Gitlab, 1);
        Approval::factory()->create(['incident_id' => $incident->id, 'status' => ApprovalStatus::Pending, 'created_at' => now()]);

        $this->signIn($this->member(Role::Security));

        $this->getJson(self::URL)->assertOk()
            ->assertJsonPath('data.0.id', $incident->id)
            ->assertJsonPath('data.0.title', 'CVE-2026-21962 base image')
            ->assertJsonPath('data.0.type', 'VULNERABILITY')
            ->assertJsonPath('data.0.severity', 'HIGH')
            ->assertJsonPath('data.0.status', 'OPEN')
            ->assertJsonPath('data.0.component', 'auth-service')
            ->assertJsonPath('data.0.environment', 'PRODUCTION')
            ->assertJsonPath('data.0.sources', ['GITLAB', 'TRIVY'])
            ->assertJsonPath('data.0.awaiting_approval', true)
            ->assertJsonPath('data.0.first_seen_at', '2026-12-18T09:00:00Z')
            ->assertJsonPath('data.0.last_seen_at', '2026-12-18T09:30:00Z')
            ->assertJsonPath('data.0.resolved_at', null)
            ->assertJsonPath('data.0.allowed_transitions', ['ACKNOWLEDGED', 'RESOLVED'])
            ->assertJsonPath('meta.total', 1)
            ->assertJsonPath('meta.per_page', 25);
    }

    public function test_an_expired_or_decided_approval_is_not_awaiting(): void
    {
        $expired = Incident::factory()->create();
        Approval::factory()->create(['incident_id' => $expired->id, 'status' => ApprovalStatus::Pending, 'created_at' => now()->subHours(2)]);
        $decided = Incident::factory()->create();
        Approval::factory()->create(['incident_id' => $decided->id, 'status' => ApprovalStatus::Approved, 'created_at' => now()]);
        $awaiting = Incident::factory()->create();
        Approval::factory()->create(['incident_id' => $awaiting->id, 'status' => ApprovalStatus::Pending, 'created_at' => now()]);

        $this->signIn($this->member(Role::Admin));

        $this->assertSame([$awaiting->id], $this->ids('awaiting_approval=1'));
        $this->assertEqualsCanonicalizing([$expired->id, $decided->id], $this->ids('awaiting_approval=0'));
    }

    public function test_filters(): void
    {
        $open = Incident::factory()->create([
            'status' => IncidentStatus::Open, 'severity' => Severity::Critical,
            'type' => IncidentType::Backend, 'environment' => Environment::Production,
        ]);
        $acknowledged = Incident::factory()->create([
            'status' => IncidentStatus::Acknowledged, 'severity' => Severity::Medium,
            'type' => IncidentType::Pipeline, 'environment' => Environment::Development,
        ]);
        $resolved = Incident::factory()->create(['status' => IncidentStatus::Resolved, 'type' => IncidentType::Vulnerability]);
        $closed = Incident::factory()->create(['status' => IncidentStatus::Closed]);

        $this->linkEvents($open, SourceType::Prometheus);
        $this->linkEvents($resolved, SourceType::Trivy);

        $this->signIn($this->member(Role::Admin));

        $this->assertEqualsCanonicalizing([$open->id, $acknowledged->id], $this->ids('state=open'));
        $this->assertEqualsCanonicalizing([$resolved->id, $closed->id], $this->ids('state=closed'));
        $this->assertSame([$acknowledged->id], $this->ids('status=ACKNOWLEDGED'));
        $this->assertSame([$open->id], $this->ids('severity=CRITICAL'));
        $this->assertSame([$acknowledged->id], $this->ids('type=PIPELINE'));
        $this->assertSame([$acknowledged->id], $this->ids('environment=DEVELOPMENT'));
        $this->assertSame([$open->id], $this->ids('source=PROMETHEUS'));
        $this->assertSame([$resolved->id], $this->ids('source=TRIVY'));
        $this->assertSame([], $this->ids('source=DOCKER'));
        $this->assertSame([$open->id], $this->ids('state=open&source=PROMETHEUS&severity=CRITICAL'));
    }

    public function test_search_by_number_component_or_title(): void
    {
        $payment = Incident::factory()->create(['component' => 'payment-api', 'title' => 'Memory saturation']);
        $billing = Incident::factory()->create(['component' => 'billing-db', 'title' => 'Connection pool 100% used']);

        $this->signIn($this->member(Role::Admin));

        $this->assertSame([$payment->id], $this->ids('search=PAYMENT'));
        $this->assertSame([$payment->id], $this->ids('search=saturation'));
        $this->assertSame([$billing->id], $this->ids('search=100%25'));
        $this->assertSame([$billing->id], $this->ids('search='.$billing->id));
        $this->assertSame([$billing->id], $this->ids('search=INC-'.str_pad((string) $billing->id, 5, '0', STR_PAD_LEFT)));
        $this->assertSame([], $this->ids('search=nothing-here'));
    }

    public function test_sorting(): void
    {
        $low = Incident::factory()->create(['severity' => Severity::Low]);
        $critical = Incident::factory()->create(['severity' => Severity::Critical]);
        $medium = Incident::factory()->create(['severity' => Severity::Medium]);

        DB::table('incidents')->where('id', $low->id)->update(['updated_at' => now()->addMinute()]);

        $this->signIn($this->member(Role::Admin));

        // Par defaut : derniere mise a jour d'abord
        $this->assertSame($low->id, $this->ids('')[0]);
        $this->assertSame([$critical->id, $medium->id, $low->id], $this->ids('sort_by=severity'));
        $this->assertSame([$low->id, $medium->id, $critical->id], $this->ids('sort_by=severity&sort_direction=asc'));
        $this->assertSame([$low->id, $critical->id, $medium->id], $this->ids('sort_by=id&sort_direction=asc'));
    }

    public function test_invalid_filters_are_refused(): void
    {
        $this->signIn($this->member(Role::Admin));

        foreach ([
            'state=all', 'status=open', 'severity=INFO', 'type=PIZZA', 'environment=prod',
            'source=PIZZA', 'awaiting_approval=maybe', 'sort_by=title', 'sort_direction=up',
            'per_page=7', 'page=0', 'search='.str_repeat('a', 256), 'search=a%00b',
        ] as $query) {
            $this->getJson(self::URL.'?'.$query)->assertUnprocessable();
        }
    }

    public function test_a_resolved_incident_can_be_closed_or_reopened(): void
    {
        Incident::factory()->create(['type' => IncidentType::Backend, 'status' => IncidentStatus::Resolved]);

        $this->signIn($this->member(Role::Admin));
        $this->getJson(self::URL)->assertOk()->assertJsonPath('data.0.allowed_transitions', ['CLOSED', 'OPEN']);
    }

    // ------------------------------------------------------------------ compteurs

    public function test_summary_counts_the_space_of_the_user(): void
    {
        $critical = Incident::factory()->create(['type' => IncidentType::Vulnerability, 'severity' => Severity::Critical]);
        Incident::factory()->create(['type' => IncidentType::Vulnerability, 'severity' => Severity::High, 'status' => IncidentStatus::Acknowledged]);
        Incident::factory()->create(['type' => IncidentType::Vulnerability, 'severity' => Severity::High, 'status' => IncidentStatus::Closed]);
        Incident::factory()->create(['type' => IncidentType::Backend, 'severity' => Severity::Critical]);
        Approval::factory()->create(['incident_id' => $critical->id, 'status' => ApprovalStatus::Pending, 'created_at' => now()]);

        $this->signIn($this->member(Role::Security));

        $this->getJson(self::URL.'/summary')->assertOk()->assertExactJson(['data' => [
            'open' => 2,
            'closed' => 1,
            'open_by_severity' => ['CRITICAL' => 1, 'HIGH' => 1, 'MEDIUM' => 0, 'LOW' => 0],
            'awaiting_approval' => 1,
        ]]);

        $this->signIn($this->member(Role::Admin));
        $this->getJson(self::URL.'/summary')->assertOk()
            ->assertJsonPath('data.open', 3)
            ->assertJsonPath('data.open_by_severity.CRITICAL', 2);
    }

    // ------------------------------------------------------------------ detail

    public function test_the_detail_of_an_incident(): void
    {
        $incident = Incident::factory()->create(['type' => IncidentType::Vulnerability]);
        Analysis::factory()->create(['incident_id' => $incident->id, 'summary' => 'Ancienne analyse']);
        Analysis::factory()->create([
            'incident_id' => $incident->id, 'method' => AnalysisMethod::Llm, 'summary' => 'Image de base vulnerable',
            'confidence' => '0.87', 'rag_sources' => [['title' => 'runbook-trivy']],
        ]);
        $approval = Approval::factory()->create(['incident_id' => $incident->id, 'status' => ApprovalStatus::Pending, 'created_at' => now()]);
        [$older, $newer] = $this->linkEvents($incident, SourceType::Trivy, 2);

        $this->signIn($this->member(Role::Security));

        $this->getJson(self::URL.'/'.$incident->id)->assertOk()
            ->assertJsonPath('data.id', $incident->id)
            ->assertJsonPath('data.sources', ['TRIVY'])
            ->assertJsonPath('data.awaiting_approval', true)
            ->assertJsonPath('data.analysis.summary', 'Image de base vulnerable')
            ->assertJsonPath('data.analysis.method', 'LLM')
            ->assertJsonPath('data.analysis.confidence', 0.87)
            ->assertJsonPath('data.analysis.rag_sources', [['title' => 'runbook-trivy']])
            ->assertJsonPath('data.approvals.0.id', $approval->id)
            ->assertJsonPath('data.approvals.0.status', 'PENDING')
            ->assertJsonPath('data.approvals.0.is_expired', false)
            ->assertJsonPath('data.approvals.0.can_decide', true)
            ->assertJsonPath('data.events_count', 2)
            ->assertJsonPath('data.events.0.id', $newer->id)
            ->assertJsonPath('data.events.1.id', $older->id)
            ->assertJsonPath('data.events.0.source', ['type' => 'TRIVY', 'name' => 'TRIVY']);
    }

    public function test_an_incident_without_analysis_nor_events(): void
    {
        $incident = Incident::factory()->create();
        $this->signIn($this->member(Role::Admin));

        $this->getJson(self::URL.'/'.$incident->id)->assertOk()
            ->assertJsonPath('data.analysis', null)
            ->assertJsonPath('data.approvals', [])
            ->assertJsonPath('data.events', [])
            ->assertJsonPath('data.events_count', 0)
            ->assertJsonPath('data.sources', []);
    }

    public function test_the_detail_of_another_space_or_unknown_incident(): void
    {
        $backend = Incident::factory()->create(['type' => IncidentType::Backend]);
        $this->signIn($this->member(Role::Security));

        $this->getJson(self::URL.'/'.$backend->id)->assertForbidden();
        $this->getJson(self::URL.'/999999')->assertNotFound();
        $this->getJson(self::URL.'/abc')->assertNotFound();
    }

    // ------------------------------------------------------------------ changement de statut

    public function test_the_life_of_an_incident(): void
    {
        $incident = Incident::factory()->create(['type' => IncidentType::Vulnerability]);
        $member = $this->member(Role::Security);
        $this->signIn($member);

        $this->changeStatus($incident, 'ACKNOWLEDGED')->assertOk()
            ->assertJsonPath('data.status', 'ACKNOWLEDGED')
            ->assertJsonPath('data.allowed_transitions', ['RESOLVED']);

        $this->changeStatus($incident, 'RESOLVED')->assertOk()
            ->assertJsonPath('data.status', 'RESOLVED')
            ->assertJsonPath('data.allowed_transitions', ['CLOSED', 'OPEN']);
        $this->assertNotNull($incident->fresh()?->resolved_at);

        // Le probleme revient : rouvert, plus de date de resolution
        $this->changeStatus($incident, 'OPEN')->assertOk()->assertJsonPath('data.resolved_at', null);

        $this->changeStatus($incident, 'RESOLVED')->assertOk();
        $resolvedAt = $incident->fresh()?->resolved_at;

        $this->changeStatus($incident, 'CLOSED')->assertOk()
            ->assertJsonPath('data.status', 'CLOSED')
            ->assertJsonPath('data.allowed_transitions', []);
        $this->assertEquals($resolvedAt, $incident->fresh()?->resolved_at);

        $records = $this->audit->records(AuditAction::IncidentStatusChanged);
        $this->assertCount(5, $records);
        $this->assertSame((string) $member->id, $records[0]->actorId);
        $this->assertSame(AuditSubject::Incident, $records[0]->subjectType);
        $this->assertSame((string) $incident->id, $records[0]->subjectId);
        $this->assertSame([
            'incident_type' => 'VULNERABILITY', 'previous_status' => 'OPEN', 'new_status' => 'ACKNOWLEDGED',
        ], $records[0]->details);
    }

    public function test_a_status_change_that_is_not_allowed(): void
    {
        $closed = Incident::factory()->create(['status' => IncidentStatus::Closed]);
        $open = Incident::factory()->create(['status' => IncidentStatus::Open]);
        $this->signIn($this->member(Role::Admin));

        $this->changeStatus($closed, 'OPEN')->assertUnprocessable();
        $this->changeStatus($open, 'CLOSED')->assertUnprocessable();
        $this->changeStatus($open, 'OPEN')->assertUnprocessable();
        $this->changeStatus($open, 'DONE')->assertUnprocessable();
        $this->patchJson(self::URL.'/'.$open->id.'/status', [])->assertUnprocessable();

        $this->assertSame(IncidentStatus::Closed, $closed->fresh()?->status);
        $this->assertSame(IncidentStatus::Open, $open->fresh()?->status);
        $this->audit->assertNotRecorded(AuditAction::IncidentStatusChanged);
    }

    public function test_only_the_responsible_role_or_the_admin_changes_the_status(): void
    {
        $incident = Incident::factory()->create(['type' => IncidentType::Vulnerability]);

        $this->signIn($this->member(Role::Backend));
        $this->changeStatus($incident, 'ACKNOWLEDGED')->assertForbidden();
        $this->assertSame(IncidentStatus::Open, $incident->fresh()?->status);
        $this->audit->assertNotRecorded(AuditAction::IncidentStatusChanged);

        $admin = $this->member(Role::Admin);
        $this->signIn($admin);
        $this->changeStatus($incident, 'ACKNOWLEDGED')->assertOk();
        $this->audit->assertRecorded(AuditAction::IncidentStatusChanged,
            fn (AuditRecord $record): bool => $record->actorId === (string) $admin->id);
    }

    public function test_an_unknown_incident_cannot_change_status(): void
    {
        $this->signIn($this->member(Role::Admin));

        $this->patchJson(self::URL.'/999999/status', ['status' => 'ACKNOWLEDGED'])->assertNotFound();
        $this->patchJson(self::URL.'/abc/status', ['status' => 'ACKNOWLEDGED'])->assertNotFound();
    }

    public function test_no_status_change_without_a_trace(): void
    {
        $incident = Incident::factory()->create();
        $this->signIn($this->member(Role::Admin));
        $this->audit->failNextWrites();

        $this->changeStatus($incident, 'ACKNOWLEDGED')->assertServerError();

        $this->assertSame(IncidentStatus::Open, $incident->fresh()?->status);
    }

    // ------------------------------------------------------------------ outils

    private function member(Role $role): User
    {
        return User::factory()->role($role)->create();
    }

    /**
     * Connexion d'un utilisateur. Oublie l'utilisateur precedent : Sanctum le garde en
     * memoire d'une requete a l'autre dans un meme test.
     */
    private function signIn(User $user): void
    {
        $this->app->make('auth')->forgetGuards();
        $this->actingAs($user, 'web');
    }

    /**
     * @return list<int>
     */
    private function ids(string $query): array
    {
        /** @var list<int> */
        return array_column($this->getJson(self::URL.'?'.$query)->assertOk()->json('data'), 'id');
    }

    private function changeStatus(Incident $incident, string $status): TestResponse
    {
        return $this->patchJson(self::URL.'/'.$incident->id.'/status', ['status' => $status]);
    }

    /**
     * Ajoute des evenements d'un type de source a l'incident, du plus ancien au plus recent.
     *
     * @return list<Event>
     */
    private function linkEvents(Incident $incident, SourceType $type, int $count = 1): array
    {
        $source = Source::query()->where('type', $type)->first() ?? Source::factory()->create(['type' => $type]);

        $events = [];
        foreach (range(1, $count) as $i) {
            $event = Event::factory()->create(['source_id' => $source->id, 'occurred_at' => now()->subMinutes(10 - $i)]);
            DB::table('incident_events')->insert([
                'incident_id' => $incident->id, 'event_id' => $event->id, 'created_at' => now(), 'updated_at' => now(),
            ]);
            $events[] = $event;
        }

        return $events;
    }
}
