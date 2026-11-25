<?php

namespace App\Modules\Incidents\Database\Factories;

use App\Modules\Incidents\Enums\AnalysisMethod;
use App\Modules\Incidents\Models\Analysis;
use App\Modules\Incidents\Models\Incident;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<Analysis>
 */
class AnalysisFactory extends Factory
{
    protected $model = Analysis::class;

    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        return [
            'incident_id' => Incident::factory(),
            'method' => AnalysisMethod::Llm,
            'summary' => fake()->sentence(),
            'probable_cause' => fake()->sentence(),
            'recommendation' => fake()->sentence(),
            'confidence' => '0.85',
            'llm_model' => 'llama3.1:8b',
            'rag_sources' => [['document' => 'runbook-memoire.md', 'score' => 0.91]],
        ];
    }
}
