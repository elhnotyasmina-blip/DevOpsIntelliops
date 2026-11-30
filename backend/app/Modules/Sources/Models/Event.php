<?php

namespace App\Modules\Sources\Models;

use App\Modules\Sources\Database\Factories\EventFactory;
use App\Modules\Sources\Enums\EventFlag;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\EventType;
use App\Modules\Sources\Enums\SourceStatus;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Casts\AsEnumCollection;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Support\Carbon;
use Illuminate\Support\Collection;

/**
 * Evenement normalise (structure "Evenement" du contrat d'echange).
 *
 * @property int $id
 * @property string $external_id
 * @property string $origin_id
 * @property int $source_id
 * @property Carbon $occurred_at
 * @property Carbon $collected_at
 * @property string $component
 * @property Environment $environment
 * @property EventType $event_type
 * @property string|null $log_level
 * @property Severity $severity
 * @property string $message
 * @property EventStatus $status
 * @property SourceStatus $source_status
 * @property Collection<int, EventFlag> $flags
 * @property string|null $fingerprint
 * @property string|null $content_hash
 * @property array<string, mixed>|null $payload
 * @property string|null $raw_ref
 * @property string|null $trace_id
 */
#[Fillable([
    'external_id', 'origin_id', 'source_id', 'occurred_at', 'collected_at', 'component',
    'environment', 'event_type', 'log_level', 'severity', 'message', 'status',
    'source_status', 'flags', 'fingerprint', 'content_hash', 'payload', 'raw_ref', 'trace_id',
])]
class Event extends Model
{
    /** @use HasFactory<EventFactory> */
    use HasFactory;

    /**
     * Valeurs par defaut des colonnes du contrat sans defaut en base.
     *
     * @var array<string, mixed>
     */
    protected $attributes = [
        'source_status' => 'NEW',
        'flags' => '[]',
    ];

    protected static function newFactory(): EventFactory
    {
        return EventFactory::new();
    }

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'occurred_at' => 'datetime',
            'collected_at' => 'datetime',
            'environment' => Environment::class,
            'event_type' => EventType::class,
            'severity' => Severity::class,
            'status' => EventStatus::class,
            'source_status' => SourceStatus::class,
            'flags' => AsEnumCollection::of(EventFlag::class),
            'payload' => 'array',
        ];
    }

    /**
     * @return BelongsTo<Source, $this>
     */
    public function source(): BelongsTo
    {
        return $this->belongsTo(Source::class);
    }
}
