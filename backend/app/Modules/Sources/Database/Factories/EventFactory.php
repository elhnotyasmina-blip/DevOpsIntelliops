<?php

namespace App\Modules\Sources\Database\Factories;

use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\EventType;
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
            'external_id' => 'EVT-'.fake()->unique()->numerify('#####'),
            'source_id' => Source::factory(),
            'occurred_at' => now(),
            'component' => fake()->randomElement(['backend', 'frontend', 'agents', 'postgres']),
            'environment' => Environment::Production,
            'event_type' => EventType::Log,
            'log_level' => 'ERROR',
            'severity' => Severity::Medium,
            'message' => fake()->sentence(),
            'status' => EventStatus::New,
            'fingerprint' => null,
            'payload' => null,
        ];
    }

    public function severity(Severity $severity): static
    {
        return $this->state(fn (array $attributes) => [
            'severity' => $severity,
        ]);
    }
}
