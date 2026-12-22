<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Contracts\IncidentDashboardReader;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Tests\TestCase;

class IncidentDashboardReaderTest extends TestCase
{
    use RefreshDatabase;

    public function test_empty_statistics_have_zero_counts_and_no_oldest_approval(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $data = app(IncidentDashboardReader::class)->read($admin);

        $this->assertSame(0, $data['active_incidents']);
        $this->assertSame(0, $data['critical_incidents']);
        $this->assertSame(0, $data['pending_approvals']);
        $this->assertNull($data['oldest_approval_minutes']);
        $this->assertSame([
            'LOW' => 0,
            'MEDIUM' => 0,
            'HIGH' => 0,
            'CRITICAL' => 0,
        ], $data['incident_severity']);
        $this->assertSame([], $data['recent_incidents']);
        $this->assertSame([], $data['pending_approval_items']);
    }

    public function test_incident_statistics_respect_status_and_role(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();
        $backend = User::factory()->role(Role::Backend)->create();

        Incident::factory()->create([
            'type' => IncidentType::Backend,
            'severity' => Severity::Critical,
            'status' => IncidentStatus::Open,
        ]);

        Incident::factory()->create([
            'type' => IncidentType::Backend,
            'severity' => Severity::High,
            'status' => IncidentStatus::Acknowledged,
        ]);

        Incident::factory()->create([
            'type' => IncidentType::Backend,
            'severity' => Severity::Critical,
            'status' => IncidentStatus::Resolved,
            'resolved_at' => now(),
        ]);

        $other = Incident::factory()->create([
            'type' => IncidentType::Frontend,
            'severity' => Severity::Critical,
            'status' => IncidentStatus::Open,
        ]);

        $reader = app(IncidentDashboardReader::class);
        $global = $reader->read($admin);
        $scoped = $reader->read($backend);

        $this->assertSame(3, $global['active_incidents']);
        $this->assertSame(2, $global['critical_incidents']);
        $this->assertSame(2, $scoped['active_incidents']);
        $this->assertSame(1, $scoped['critical_incidents']);
        $this->assertSame(1, $scoped['incident_severity']['HIGH']);
        $this->assertSame(1, $scoped['incident_severity']['CRITICAL']);

        $this->assertNotContains(
            $other->id,
            array_column($scoped['recent_incidents'], 'id'),
        );
    }

    public function test_pending_approvals_exclude_expired_decided_and_invisible_items(): void
    {
        $this->travelTo(Carbon::parse('2026-12-13 12:00:00', 'UTC'));
        config(['incidents.approval_ttl_minutes' => 30]);

        $backend = User::factory()->role(Role::Backend)->create();
        $admin = User::factory()->role(Role::Admin)->create();

        $incident = Incident::factory()->create([
            'type' => IncidentType::Backend,
        ]);

        $otherIncident = Incident::factory()->create([
            'type' => IncidentType::Frontend,
        ]);

        $oldest = Approval::factory()->create([
            'incident_id' => $incident->id,
            'created_at' => now()->subMinutes(20),
        ]);

        $newest = Approval::factory()->create([
            'incident_id' => $incident->id,
            'created_at' => now()->subMinutes(5),
        ]);

        Approval::factory()->create([
            'incident_id' => $incident->id,
            'created_at' => now()->subMinutes(30),
        ]);

        Approval::factory()->create([
            'incident_id' => $incident->id,
            'created_at' => now()->subMinutes(40),
        ]);

        Approval::factory()->create([
            'incident_id' => $incident->id,
            'status' => ApprovalStatus::Approved,
            'decided_by' => $backend->id,
            'decided_at' => now(),
        ]);

        Approval::factory()->create([
            'incident_id' => $otherIncident->id,
            'created_at' => now()->subMinutes(25),
        ]);

        $reader = app(IncidentDashboardReader::class);
        $scoped = $reader->read($backend);
        $global = $reader->read($admin);

        $this->assertSame(2, $scoped['pending_approvals']);
        $this->assertSame(20, $scoped['oldest_approval_minutes']);
        $this->assertSame(
            [$oldest->id, $newest->id],
            array_column($scoped['pending_approval_items'], 'id'),
        );

        $this->assertSame(3, $global['pending_approvals']);
        $this->assertSame(25, $global['oldest_approval_minutes']);
    }

    public function test_recent_lists_are_limited_to_five_items(): void
    {
        $this->travelTo(Carbon::parse('2026-12-13 12:00:00', 'UTC'));
        config(['incidents.approval_ttl_minutes' => 30]);

        $admin = User::factory()->role(Role::Admin)->create();

        $incidentIds = [];
        $approvalIds = [];

        for ($i = 0; $i < 7; $i++) {
            $incident = Incident::factory()->create([
                'last_seen_at' => now()->subMinutes($i),
            ]);

            $approval = Approval::factory()->create([
                'incident_id' => $incident->id,
                'created_at' => now()->subMinutes($i),
            ]);

            $incidentIds[] = $incident->id;
            $approvalIds[] = $approval->id;
        }

        $data = app(IncidentDashboardReader::class)->read($admin);

        $this->assertSame(7, $data['active_incidents']);
        $this->assertSame(7, $data['pending_approvals']);
        $this->assertSame(
            array_slice($incidentIds, 0, 5),
            array_column($data['recent_incidents'], 'id'),
        );
        $this->assertSame(
            array_slice(array_reverse($approvalIds), 0, 5),
            array_column($data['pending_approval_items'], 'id'),
        );
    }
}
