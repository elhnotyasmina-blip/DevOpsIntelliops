<?php

namespace App\Modules\Sources\Models;

use App\Modules\Sources\Database\Factories\SourceFactory;
use App\Modules\Sources\Enums\SourceType;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;
use Illuminate\Support\Carbon;

/**
 * Outil dont la plateforme collecte les evenements (GitLab, Trivy, Prometheus...).
 *
 * @property int $id
 * @property string $name
 * @property SourceType $type
 * @property bool $is_active
 * @property Carbon|null $last_event_at
 * @property Carbon|null $created_at
 * @property Carbon|null $updated_at
 */
#[Fillable(['name', 'type', 'is_active', 'last_event_at'])]
class Source extends Model
{
    /** @use HasFactory<SourceFactory> */
    use HasFactory;

    protected static function newFactory(): SourceFactory
    {
        return SourceFactory::new();
    }

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'type' => SourceType::class,
            'is_active' => 'boolean',
            'last_event_at' => 'datetime',
        ];
    }

    /**
     * @return HasMany<Event, $this>
     */
    public function events(): HasMany
    {
        return $this->hasMany(Event::class);
    }
}
