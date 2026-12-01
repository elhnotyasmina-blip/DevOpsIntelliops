<?php

namespace App\Modules\Incidents\Tests\Unit;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Models\Analysis;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Enums\Role;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use InvalidArgumentException;
use Tests\TestCase;

class IncidentModelsTest extends TestCase
{
    use RefreshDatabase;

    public function test_each_incident_type_has_a_distinct_responsible_role(): void
    {
        $roles = array_map(fn (IncidentType $type) => $type->responsibleRole(), IncidentType::cases());

        $this->assertCount(6, IncidentType::cases());
        $this->assertCount(6, array_unique(array_map(fn (Role $role) => $role->value, $roles)));
        $this->assertNotContains(Role::Admin, $roles);
    }

    public function test_vulnerability_is_handled_by_security(): void
    {
        $this->assertSame(Role::Security, IncidentType::Vulnerability->responsibleRole());
    }

    public function test_incident_has_analyses_and_approvals(): void
    {
        $incident = Incident::factory()->create();
        Analysis::factory()->for($incident)->create();
        Approval::factory()->for($incident)->create();

        $this->assertCount(1, $incident->analyses);
        $this->assertCount(1, $incident->approvals);
        $this->assertTrue($incident->approvals->firstOrFail()->isPending());
    }

    public function test_incident_severity_starts_at_low(): void
    {
        $this->assertNotContains(Severity::Info, Severity::forIncident());
        $this->assertSame(Severity::Low, Severity::forIncident()[0]);
    }

    public function test_incident_cannot_be_saved_with_info_severity(): void
    {
        $this->expectException(InvalidArgumentException::class);

        Incident::factory()->create(['severity' => Severity::Info]);
    }

    public function test_analysis_keeps_rag_sources_and_confidence(): void
    {
        $analysis = Analysis::factory()->create()->fresh();

        $this->assertNotNull($analysis);
        $this->assertSame('0.85', $analysis->confidence);
        $this->assertSame('runbook-memoire.md', $analysis->rag_sources[0]['document'] ?? null);
    }
}
