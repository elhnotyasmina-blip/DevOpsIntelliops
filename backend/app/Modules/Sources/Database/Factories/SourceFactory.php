<?php

namespace App\Modules\Sources\Database\Factories;

use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Source;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<Source>
 */
class SourceFactory extends Factory
{
    protected $model = Source::class;

    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        $type = fake()->randomElement(SourceType::cases());

        return [
            'name' => $type->value.' '.fake()->unique()->numerify('###'),
            'type' => $type,
            'is_active' => true,
            'last_event_at' => null,
        ];
    }

    public function inactive(): static
    {
        return $this->state(fn (array $attributes) => [
            'is_active' => false,
        ]);
    }
}
