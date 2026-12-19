<?php

namespace App\Modules\Sources\Database\Factories;

use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Source;
use Illuminate\Database\Eloquent\Factories\Factory;
use LogicException;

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
        return [
            // Une seule source par type : le nom reprend le type, comme dans SourcesSeeder
            'name' => fn (array $attributes) => $attributes['type'] instanceof SourceType
                ? $attributes['type']->value
                : $attributes['type'],
            'type' => $this->freeType(),
            'is_active' => true,
            'last_event_at' => null,
        ];
    }

    /**
     * Un type encore sans source en base (contrainte unique sur sources.type).
     * Limite : ->count(n) construit les n sources avant de les enregistrer, et peut donc
     * tirer deux fois le meme type ; preciser alors les types avec ->sequence().
     */
    private function freeType(): SourceType
    {
        $used = Source::query()->toBase()->pluck('type')->all();
        $free = array_values(array_filter(
            SourceType::cases(),
            fn (SourceType $type) => ! in_array($type->value, $used, true),
        ));

        if ($free === []) {
            throw new LogicException('Toutes les sources existent deja : une seule source par type.');
        }

        return fake()->randomElement($free);
    }

    public function inactive(): static
    {
        return $this->state(fn (array $attributes) => [
            'is_active' => false,
        ]);
    }
}
