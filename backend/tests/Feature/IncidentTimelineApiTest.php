<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\AnalysisMethod;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Analysis;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Testing\TestResponse;
use Tests\TestCase;

/**
 * Chronologie du traitement d'un incident : 6 etapes fixes, construites avec les donnees
 * du backend, jamais avec le journal d'audit.
 */
class IncidentTimelineApiTest extends TestCase
{
    use RefreshDatabase;

    private const STAGES = ['EVENT_RECEIVED', 'EXTRACTION', 'ANALYSIS', 'HUMAN_APPROVAL', 'NOTIFICATION', 'HUMAN_HANDLING'];

    // ------------------------------------------------------------------ acces

    public function test_access_follows_the_space_of_the_incident(): void
    {
        $incident = Incident::factory()->create(['type' => IncidentType::Vulnerability]);

        $this->getJson($this->url($incident))->assertUnauthorized();

        $this->signIn(User::factory()->create(['role' => null]));
        $this->getJson($this->url($incident))->assertForbidden();

        $this->signIn($this->member(Role::Backend));
        $this->getJson($this->url($incident))->assertForbidden();

        $this->signIn($this->member(Role::Security));
        $this->getJson($this->url($incident))->assertOk();

        $this->signIn($this->member(Role::Admin));
        $this->getJson($this->url($incident))->assertOk();
        $this->getJson('/api/v1/incidents/999999/timeline')->assertNotFound();
        $this->getJson('/api/v1/incidents/abc/timeline')->assertNotFound();
    }

    // ------------------------------------------------------------------ etapes

    public function test_a_new_incident_shows_the_six_stages_in_order(): void
    {
        $incident = Incident::factory()->create();
        $this->signIn($this->member(Role::Admin));

        $response = $this->getJson($this->url($incident))->assertOk()
            ->assertJsonPath('data.incident_id', $incident->id);

        $this->assertSame(self::STAGES, array_column($response->json('data.stages'), 'key'));
        $this->assertSame(
            ['NOT_REACHED', 'NOT_REACHED', 'PENDING', 'NOT_REACHED', 'NOT_REACHED', 'PENDING'],
            array_column($response->json('data.stages'), 'status'),
        );
        $response->assertJsonPath('data.stages.0.at', null)
            ->assertJsonPath('data.stages.5.details.current_status', 'OPEN')
            ->assertJsonPath('data.stages.5.details.changes', []);

        // Un resume vide reste un objet JSON
        $this->assertStringContainsString('"details":{}', (string) $response->getContent());
    }

    public function test_a_fully_handled_incident(): void
    {
        $incident = Incident::factory()->create(['type' => IncidentType::Vulnerability]);
        $this->linkEvent($incident, SourceType::Trivy, '2026-12-18 10:42:00', '2026-12-18 10:42:05', '2026-12-18 10:42:08');
        $this->linkEvent($incident, SourceType::Gitlab, '2026-12-18 10:43:00', '2026-12-18 10:43:05', '2026-12-18 10:43:08');
        Analysis::factory()->create([
            'incident_id' => $incident->id, 'method' => AnalysisMethod::Llm, 'confidence' => '0.92', 'llm_model' => 'llama3',
        ]);

        $yasmina = User::factory()->role(Role::Security)->create(['name' => 'Yasmina']);
        Approval::factory()->create([
            'incident_id' => $incident->id, 'action' => 'RESTART_SERVICE', 'risk' => 'HIGH',
            'status' => ApprovalStatus::Approved, 'decided_by' => $yasmina->id,
            'decided_at' => '2026-12-18 10:45:00', 'created_at' => '2026-12-18 10:44:00',
        ]);
        $this->notification($incident, Channel::Email, NotificationStatus::Sent, '2026-12-18 10:46:00');
        $this->notification($incident, Channel::Teams, NotificationStatus::Failed);

        // Le traitement humain passe par la vraie route : l'historique est ecrit par le service
        $this->signIn($yasmina);
        $this->changeStatus($incident, 'ACKNOWLEDGED');
        $this->changeStatus($incident, 'RESOLVED');
        $this->changeStatus($incident, 'CLOSED');

        $response = $this->getJson($this->url($incident))->assertOk();

        $this->assertSame(
            ['COMPLETED', 'COMPLETED', 'COMPLETED', 'COMPLETED', 'COMPLETED', 'COMPLETED'],
            array_column($response->json('data.stages'), 'status'),
        );
        $response
            ->assertJsonPath('data.stages.0.at', '2026-12-18T10:42:05Z')
            ->assertJsonPath('data.stages.0.details.events_count', 2)
            ->assertJsonPath('data.stages.0.details.sources', ['GITLAB', 'TRIVY'])
            ->assertJsonPath('data.stages.0.details.first_occurred_at', '2026-12-18T10:42:00Z')
            ->assertJsonPath('data.stages.1.at', '2026-12-18T10:42:08Z')
            ->assertJsonPath('data.stages.2.details.method', 'LLM')
            ->assertJsonPath('data.stages.2.details.confidence', 0.92)
            ->assertJsonPath('data.stages.2.details.llm_model', 'llama3')
            ->assertJsonPath('data.stages.3.at', '2026-12-18T10:45:00Z')
            ->assertJsonPath('data.stages.3.details.action', 'RESTART_SERVICE')
            ->assertJsonPath('data.stages.3.details.approval_status', 'APPROVED')
            ->assertJsonPath('data.stages.3.details.decided_by', ['id' => $yasmina->id, 'name' => 'Yasmina', 'role' => 'SECURITY'])
            ->assertJsonPath('data.stages.4.at', '2026-12-18T10:46:00Z')
            ->assertJsonPath('data.stages.4.details.deliveries_count', 2)
            ->assertJsonPath('data.stages.4.details.failed_count', 1)
            ->assertJsonPath('data.stages.4.details.channels', ['EMAIL' => 'SENT', 'TEAMS' => 'FAILED'])
            ->assertJsonPath('data.stages.5.details.current_status', 'CLOSED')
            ->assertJsonCount(3, 'data.stages.5.details.changes')
            ->assertJsonPath('data.stages.5.details.changes.0.from_status', 'OPEN')
            ->assertJsonPath('data.stages.5.details.changes.0.to_status', 'ACKNOWLEDGED')
            ->assertJsonPath('data.stages.5.details.changes.0.changed_by.name', 'Yasmina')
            ->assertJsonPath('data.stages.5.details.changes.2.to_status', 'CLOSED');

        // Jamais de destinataire ni de message dans la chronologie
        $this->assertStringNotContainsString('recipient', (string) $response->getContent());
    }

    public function test_the_approval_stage(): void
    {
        $this->signIn($this->member(Role::Admin));

        // Analyse sans action sensible proposee : validation pas necessaire
        $noAction = Incident::factory()->create();
        Analysis::factory()->create(['incident_id' => $noAction->id]);
        $this->assertSame('SKIPPED', $this->stage($noAction, 3)['status']);

        $pending = Incident::factory()->create();
        Approval::factory()->create(['incident_id' => $pending->id, 'status' => ApprovalStatus::Pending, 'created_at' => now()]);
        $this->assertSame('PENDING', $this->stage($pending, 3)['status']);

        $expired = Incident::factory()->create();
        Approval::factory()->create(['incident_id' => $expired->id, 'status' => ApprovalStatus::Pending, 'created_at' => now()->subHours(2)]);
        $stage = $this->stage($expired, 3);
        $this->assertSame('FAILED', $stage['status']);
        $this->assertTrue($stage['details']['is_expired']);

        $rejected = Incident::factory()->create();
        Approval::factory()->create([
            'incident_id' => $rejected->id, 'status' => ApprovalStatus::Rejected, 'decided_at' => now(), 'created_at' => now(),
        ]);
        $this->assertSame('FAILED', $this->stage($rejected, 3)['status']);
    }

    public function test_the_notification_stage(): void
    {
        $this->signIn($this->member(Role::Admin));

        $failed = Incident::factory()->create();
        $this->notification($failed, Channel::Email, NotificationStatus::Failed);
        $this->notification($failed, Channel::Teams, NotificationStatus::Failed);
        $this->assertSame('FAILED', $this->stage($failed, 4)['status']);

        $pending = Incident::factory()->create();
        $this->notification($pending, Channel::Email, NotificationStatus::Pending);
        $this->assertSame('PENDING', $this->stage($pending, 4)['status']);

        // Le canal de secours a fonctionne : etape reussie
        $fallback = Incident::factory()->create();
        $this->notification($fallback, Channel::Email, NotificationStatus::Failed);
        $this->notification($fallback, Channel::Email, NotificationStatus::FallbackSent, '2026-12-18 11:00:00');
        $stage = $this->stage($fallback, 4);
        $this->assertSame('COMPLETED', $stage['status']);
        $this->assertSame(['EMAIL' => 'FALLBACK_SENT'], $stage['details']['channels']);
    }

    public function test_the_human_handling_stage_is_pending_until_resolved(): void
    {
        $incident = Incident::factory()->create(['type' => IncidentType::Backend]);
        $this->signIn($this->member(Role::Backend));

        $this->changeStatus($incident, 'ACKNOWLEDGED');
        $this->assertSame('PENDING', $this->stage($incident, 5)['status']);

        $this->changeStatus($incident, 'RESOLVED');
        $this->assertSame('COMPLETED', $this->stage($incident, 5)['status']);

        // Rouvert : de nouveau en attente
        $this->changeStatus($incident, 'OPEN');
        $stage = $this->stage($incident, 5);
        $this->assertSame('PENDING', $stage['status']);
        $this->assertCount(3, $stage['details']['changes']);
    }

    public function test_a_deleted_user_has_no_name_in_the_history(): void
    {
        $incident = Incident::factory()->create();
        $member = $this->member(Role::Backend);
        $this->signIn($member);
        $this->changeStatus($incident, 'ACKNOWLEDGED');

        $this->signIn($this->member(Role::Admin));
        $member->delete();

        $this->assertNull($this->stage($incident, 5)['details']['changes'][0]['changed_by']);
    }

    // ------------------------------------------------------------------ historique des statuts

    public function test_each_status_change_is_kept_in_the_history(): void
    {
        $incident = Incident::factory()->create();
        $admin = $this->member(Role::Admin);
        $this->signIn($admin);

        $this->changeStatus($incident, 'RESOLVED');

        $this->assertDatabaseHas('incident_status_changes', [
            'incident_id' => $incident->id, 'from_status' => 'OPEN', 'to_status' => 'RESOLVED', 'changed_by' => $admin->id,
        ]);
    }

    public function test_a_refused_or_failed_change_writes_no_history(): void
    {
        $incident = Incident::factory()->create(['status' => IncidentStatus::Closed]);
        $open = Incident::factory()->create();
        $this->signIn($this->member(Role::Admin));

        $this->patchJson('/api/v1/incidents/'.$incident->id.'/status', ['status' => 'OPEN'])->assertUnprocessable();

        // Pas de changement sans sa trace d'audit : l'historique est annule avec le reste
        $this->audit->failNextWrites();
        $this->patchJson('/api/v1/incidents/'.$open->id.'/status', ['status' => 'ACKNOWLEDGED'])->assertServerError();

        $this->assertDatabaseCount('incident_status_changes', 0);
    }

    // ------------------------------------------------------------------ outils

    private function url(Incident $incident): string
    {
        return '/api/v1/incidents/'.$incident->id.'/timeline';
    }

    /**
     * @return array{key: string, status: string, at: string|null, details: array<string, mixed>}
     */
    private function stage(Incident $incident, int $index): array
    {
        /** @var array{key: string, status: string, at: string|null, details: array<string, mixed>} */
        return $this->getJson($this->url($incident))->assertOk()->json('data.stages.'.$index);
    }

    private function changeStatus(Incident $incident, string $status): TestResponse
    {
        return $this->patchJson('/api/v1/incidents/'.$incident->id.'/status', ['status' => $status])->assertOk();
    }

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

    private function linkEvent(Incident $incident, SourceType $type, string $occurredAt, string $collectedAt, string $recordedAt): void
    {
        $source = Source::query()->where('type', $type)->first() ?? Source::factory()->create(['type' => $type]);
        $event = Event::factory()->create([
            'source_id' => $source->id, 'occurred_at' => $occurredAt, 'collected_at' => $collectedAt,
        ]);
        DB::table('events')->where('id', $event->id)->update(['created_at' => $recordedAt]);
        DB::table('incident_events')->insert(['incident_id' => $incident->id, 'event_id' => $event->id]);
    }

    private function notification(Incident $incident, Channel $channel, NotificationStatus $status, ?string $sentAt = null): void
    {
        NotificationLog::factory()->create([
            'incident_id' => $incident->id, 'channel' => $channel, 'status' => $status, 'sent_at' => $sentAt,
        ]);
    }
}
