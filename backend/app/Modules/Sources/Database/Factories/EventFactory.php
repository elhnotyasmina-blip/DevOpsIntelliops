<?php

namespace App\Modules\Sources\Database\Factories;

use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\EventType;
use App\Modules\Sources\Enums\SourceStatus;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<Event>
 */
class EventFactory extends Factory
{
    protected $model = Event::class;

    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        return [
            // Identifiant attribue par l'agent 1 (UUID)
            'external_id' => fake()->unique()->uuid(),
            'origin_id' => 'origin-'.fake()->unique()->numerify('######'),
            'source_id' => Source::factory(),
            'occurred_at' => now()->subSeconds(5),
            'collected_at' => now(),
            'component' => fake()->randomElement(['backend', 'frontend', 'agents', 'postgres']),
            'environment' => Environment::Production,
            'event_type' => EventType::Log,
            'log_level' => 'ERROR',
            'severity' => Severity::Medium,
            'message' => fake()->sentence(),
            'status' => EventStatus::New,
            'source_status' => SourceStatus::New,
            'flags' => [],
            'fingerprint' => null,
            'payload' => null,
            'raw_ref' => 'raw/'.fake()->uuid().'.json',
            'trace_id' => fake()->uuid(),
        ];
    }

    public function severity(Severity $severity): static
    {
        return $this->state(fn (array $attributes) => [
            'severity' => $severity,
        ]);
    }
}
