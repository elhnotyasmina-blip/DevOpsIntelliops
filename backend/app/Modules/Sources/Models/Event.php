<?php

namespace App\Modules\Sources\Models;

use App\Modules\Sources\Database\Factories\EventFactory;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\EventType;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Support\Carbon;

/**
 * Evenement normalise (structure "Evenement" du contrat d'echange).
 *
 * @property int $id
 * @property string $external_id
 * @property int $source_id
 * @property Carbon $occurred_at
 * @property string $component
 * @property Environment $environment
 * @property EventType $event_type
 * @property string|null $log_level
 * @property Severity $severity
 * @property string $message
 * @property EventStatus $status
 * @property string|null $fingerprint
 * @property array<string, mixed>|null $payload
 */
#[Fillable([
    'external_id', 'source_id', 'occurred_at', 'component', 'environment', 'event_type',
    'log_level', 'severity', 'message', 'status', 'fingerprint', 'payload',
])]
class Event extends Model
{
    /** @use HasFactory<EventFactory> */
    use HasFactory;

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
            'environment' => Environment::class,
            'event_type' => EventType::class,
            'severity' => Severity::class,
            'status' => EventStatus::class,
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
