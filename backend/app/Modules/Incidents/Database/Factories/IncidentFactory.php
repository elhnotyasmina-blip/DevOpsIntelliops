<?php

namespace App\Modules\Incidents\Database\Factories;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Incident;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<Incident>
 */
class IncidentFactory extends Factory
{
    protected $model = Incident::class;

    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        return [
            'title' => fake()->sentence(4),
            'type' => IncidentType::Backend,
            'severity' => Severity::High,
            'status' => IncidentStatus::Open,
            'component' => 'backend',
            'environment' => Environment::Production,
            'first_seen_at' => now()->subMinutes(20),
            'last_seen_at' => now(),
            'resolved_at' => null,
        ];
    }

    public function type(IncidentType $type): static
    {
        return $this->state(fn (array $attributes) => [
            'type' => $type,
        ]);
    }
}
