<?php

namespace App\Modules\Incidents\Database\Factories;

use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<Approval>
 */
class ApprovalFactory extends Factory
{
    protected $model = Approval::class;

    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        return [
            'incident_id' => Incident::factory(),
            'action' => 'Redemarrer PostgreSQL',
            'risk' => Severity::High,
            'evidence' => '14 redemarrages en 20 minutes',
            'status' => ApprovalStatus::Pending,
            'decided_by' => null,
            'decided_at' => null,
            'comment' => null,
        ];
    }
}
