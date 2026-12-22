<?php

namespace Tests\Feature;

use App\Modules\Incidents\Enums\AnalysisMethod;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Analysis;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Sources\Enums\EventFlag;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditVerificationLog;
use App\Shared\Enums\Severity;
use App\Shared\Metrics\MetricsCollector;
use App\Shared\Metrics\MetricsRegistry;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use RuntimeException;
use Tests\Concerns\InteractsWithAuditTable;
use Tests\Concerns\IssuesKeycloakTokens;
use Tests\InternalApiTestCase;

/**
 * Mesures metier lues par Prometheus : GET /api/v1/internal/metrics (conteneur backend-internal).
 */
class MetricsApiTest extends InternalApiTestCase
{
    use InteractsWithAuditTable;
    use IssuesKeycloakTokens;
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();

        $this->configureKeycloak();
        $this->fakeJwks([$this->jwk('kid-1')]);
    }

    private function metrics(): string
    {
        $response = $this->withToken($this->tokenFor('intelliops-prometheus'))
            ->get('/api/v1/internal/metrics')
            ->assertOk()
            ->assertHeader('Content-Type', 'text/plain; version=0.0.4; charset=utf-8');

        return (string) $response->getContent();
    }

    public function test_prometheus_reads_the_metrics_and_agents_cannot(): void
    {
        $this->assertStringContainsString('# TYPE intelliops_users gauge', $this->metrics());

        // Les agents sont reconnus mais n'ont pas le droit metrics:read
        foreach (['intelliops-agent-extraction', 'intelliops-agent-analysis', 'intelliops-agent-notification', 'intelliops-orchestrator'] as $clientId) {
            $this->withToken($this->tokenFor($clientId))
                ->get('/api/v1/internal/metrics')
                ->assertForbidden();
        }
    }

    public function test_request_without_token_is_unauthenticated(): void
    {
        $this->getJson('/api/v1/internal/metrics')->assertUnauthorized();
    }

    public function test_every_known_value_is_exposed_even_at_zero(): void
    {
        $body = $this->metrics();

        $this->assertStringContainsString('intelliops_events{source_type="ZAP",status="NOTIFIED"} 0', $body);
        $this->assertStringContainsString('intelliops_incidents{severity="CRITICAL",status="CLOSED"} 0', $body);
        $this->assertStringNotContainsString('severity="INFO"', $body);
        $this->assertStringContainsString('intelliops_notifications_failed_15m{channel="TEAMS"} 0', $body);
        $this->assertStringContainsString('intelliops_approvals_expired_15m 0', $body);
        $this->assertStringContainsString('intelliops_login_failures_15m 0', $body);

        foreach (['sources', 'incidents', 'notifications', 'users', 'audit', 'http'] as $collector) {
            $this->assertStringContainsString("intelliops_metrics_collector_success{collector=\"{$collector}\"} 1", $body);
        }
    }

    public function test_counts_events_incidents_and_approvals(): void
    {
        $gitlab = Source::factory()->create(['type' => SourceType::Gitlab]);
        Event::factory()->count(2)->for($gitlab)->create(['status' => EventStatus::Analyzed]);
        Event::factory()->for($gitlab)->create(['flags' => [EventFlag::SuspectedInjection]]);
        Event::factory()->for($gitlab)->create([
            'flags' => [EventFlag::SuspectedInjection],
            'collected_at' => now()->subDays(2), // hors des dernieres 24 h
        ]);

        $incident = Incident::factory()->create(['severity' => Severity::Critical, 'status' => IncidentStatus::Open]);
        Analysis::factory()->count(2)->for($incident)->create(['method' => AnalysisMethod::Llm]);
        Analysis::factory()->create(['method' => AnalysisMethod::Rule]);

        $ttl = (int) config('incidents.approval_ttl_minutes');
        $this->approvalCreated(ApprovalStatus::Pending, now()->subMinutes(5));            // encore dans les temps
        $this->approvalCreated(ApprovalStatus::Pending, now()->subMinutes($ttl + 5));     // expiree a l'instant
        $this->approvalCreated(ApprovalStatus::Pending, now()->subMinutes($ttl + 120));   // expiree depuis longtemps
        $this->approvalCreated(ApprovalStatus::Approved, now()->subMinutes($ttl + 5));    // decidee : pas expiree

        $body = $this->metrics();

        $this->assertStringContainsString('intelliops_events{source_type="GITLAB",status="ANALYZED"} 2', $body);
        $this->assertStringContainsString('intelliops_events{source_type="GITLAB",status="NEW"} 2', $body);
        $this->assertStringContainsString('intelliops_events_suspected_injection_24h{source_type="GITLAB"} 1', $body);
        $this->assertStringContainsString('intelliops_incidents{severity="CRITICAL",status="OPEN"} 1', $body);
        // Un incident analyse deux fois par le LLM compte une fois
        $this->assertStringContainsString('intelliops_incidents_by_method{method="LLM"} 1', $body);
        $this->assertStringContainsString('intelliops_incidents_by_method{method="RULE"} 1', $body);
        $this->assertStringContainsString('intelliops_approvals{status="PENDING"} 3', $body);
        $this->assertStringContainsString('intelliops_approvals_expired 2', $body);
        $this->assertStringContainsString('intelliops_approvals_expired_15m 1', $body);
    }

    public function test_counts_notifications_users_and_security_signals(): void
    {
        $this->notificationCreated(Channel::Email, NotificationStatus::Failed, now()->subMinutes(2));
        $this->notificationCreated(Channel::Email, NotificationStatus::Failed, now()->subHours(3));
        $this->notificationCreated(Channel::Teams, NotificationStatus::Sent, now()->subHours(3));
        $this->notificationCreated(Channel::Email, NotificationStatus::Sent, now()->subDays(2)); // hors 24 h

        User::factory()->count(2)->active()->create();
        User::factory()->pending()->create();

        $this->insertAuditRow(['action' => AuditAction::UserLoginFailed->value, 'details' => ['email' => 'victime@example.com']]);
        $this->insertAuditRow(['action' => AuditAction::UserLoginFailed->value]);
        $this->insertAuditRow(['action' => AuditAction::AgentScopeDenied->value, 'actor_type' => 'AGENT', 'actor_id' => 'intelliops-agent-extraction']);

        $body = $this->metrics();

        $this->assertStringContainsString('intelliops_notifications_24h{channel="EMAIL",status="FAILED"} 2', $body);
        $this->assertStringContainsString('intelliops_notifications_24h{channel="TEAMS",status="SENT"} 1', $body);
        $this->assertStringContainsString('intelliops_notifications_24h{channel="EMAIL",status="SENT"} 0', $body);
        $this->assertStringContainsString('intelliops_notifications_failed_15m{channel="EMAIL"} 1', $body);
        $this->assertStringContainsString('intelliops_users{status="ACTIVE"} 2', $body);
        $this->assertStringContainsString('intelliops_users{status="PENDING"} 1', $body);
        $this->assertStringContainsString('intelliops_login_failures_15m 2', $body);
        $this->assertStringContainsString('intelliops_agent_scope_denied_15m 1', $body);

        // Des comptages seulement : aucune donnee personnelle ni identifiant
        $this->assertStringNotContainsString('@', $body);
        $this->assertStringNotContainsString('intelliops-agent', $body);
    }

    public function test_exposes_the_last_audit_verification(): void
    {
        // Jamais verifie : date a 0, et surtout pas "0 ligne alteree" (qui voudrait dire intact)
        $body = $this->metrics();
        $this->assertStringContainsString("\nintelliops_audit_last_verification_timestamp_seconds 0\n", $body);
        $this->assertStringNotContainsString("\nintelliops_audit_altered_rows ", $body);

        $this->freezeSecond();
        $this->app->make(AuditVerificationLog::class)->record(3);

        $body = $this->metrics();
        $this->assertStringContainsString("\nintelliops_audit_altered_rows 3\n", $body);
        $this->assertStringContainsString("\nintelliops_audit_last_verification_timestamp_seconds ".now()->getTimestamp()."\n", $body);
    }

    public function test_exposes_the_last_event_received_per_source(): void
    {
        // Aucun evenement : aucune valeur, l'alerte NoEventsReceived ne peut pas sonner
        $this->assertStringNotContainsString("\nintelliops_last_event_timestamp_seconds{", $this->metrics());

        $received = now()->subDays(4)->startOfSecond();
        $event = Event::factory()->for(Source::factory()->create(['type' => SourceType::Gitlab]))->create([
            'collected_at' => now()->addYear(), // horloge de l'agent fausse : ignoree
        ]);
        DB::table('events')->where('id', $event->id)->update(['created_at' => $received]);

        $body = $this->metrics();
        $this->assertStringContainsString('intelliops_last_event_timestamp_seconds{source_type="GITLAB"} '.$received->getTimestamp(), $body);
        $this->assertStringNotContainsString('intelliops_last_event_timestamp_seconds{source_type="ZAP"}', $body);
    }

    public function test_a_failing_collector_does_not_hide_the_others_nor_leak_its_error(): void
    {
        $this->app->make(MetricsRegistry::class)->register(FailingMetricsCollector::class);

        $body = $this->metrics();

        $this->assertStringContainsString('intelliops_metrics_collector_success{collector="en-panne"} 0', $body);
        $this->assertStringContainsString('intelliops_metrics_collector_success{collector="users"} 1', $body);
        $this->assertStringNotContainsString('mot de passe', $body);
    }

    private function approvalCreated(ApprovalStatus $status, \DateTimeInterface $createdAt): void
    {
        $approval = Approval::factory()->create(['status' => $status]);
        DB::table('approvals')->where('id', $approval->id)->update(['created_at' => $createdAt]);
    }

    private function notificationCreated(Channel $channel, NotificationStatus $status, \DateTimeInterface $createdAt): void
    {
        $log = NotificationLog::factory()->create(['incident_id' => Incident::factory(), 'channel' => $channel, 'status' => $status]);
        DB::table('notification_logs')->where('id', $log->id)->update(['created_at' => $createdAt]);
    }
}

final class FailingMetricsCollector implements MetricsCollector
{
    public function name(): string
    {
        return 'en-panne';
    }

    public function collect(): array
    {
        throw new RuntimeException('connexion refusee : mot de passe incorrect');
    }
}
