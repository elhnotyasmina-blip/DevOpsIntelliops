<?php

namespace App\Modules\Incidents\Models;

use App\Modules\Incidents\Database\Factories\AnalysisFactory;
use App\Modules\Incidents\Enums\AnalysisMethod;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/**
 * Structure "Analyse" du contrat d'echange.
 *
 * @property int $id
 * @property int $incident_id
 * @property AnalysisMethod $method
 * @property string $summary
 * @property string|null $probable_cause
 * @property string|null $recommendation
 * @property string|null $confidence
 * @property string|null $llm_model
 * @property list<array<string, mixed>>|null $rag_sources
 */
#[Fillable([
    'incident_id', 'method', 'summary', 'probable_cause', 'recommendation',
    'confidence', 'llm_model', 'rag_sources',
])]
class Analysis extends Model
{
    /** @use HasFactory<AnalysisFactory> */
    use HasFactory;

    protected $table = 'analyses';

    protected static function newFactory(): AnalysisFactory
    {
        return AnalysisFactory::new();
    }

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'method' => AnalysisMethod::class,
            'confidence' => 'decimal:2',
            'rag_sources' => 'array',
        ];
    }

    /**
     * @return BelongsTo<Incident, $this>
     */
    public function incident(): BelongsTo
    {
        return $this->belongsTo(Incident::class);
    }
}
