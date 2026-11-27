<?php

namespace App\Modules\Notifications\Models;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Database\Factories\NotificationRuleFactory;
use App\Modules\Notifications\Enums\Channel;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;

/**
 * Regle de routage : canal a utiliser selon le type et la criticite de l'incident.
 *
 * @property int $id
 * @property IncidentType|null $incident_type
 * @property Severity $min_severity
 * @property Channel $channel
 * @property bool $is_active
 */
#[Fillable(['incident_type', 'min_severity', 'channel', 'is_active'])]
class NotificationRule extends Model
{
    /** @use HasFactory<NotificationRuleFactory> */
    use HasFactory;

    protected static function newFactory(): NotificationRuleFactory
    {
        return NotificationRuleFactory::new();
    }

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'incident_type' => IncidentType::class,
            'min_severity' => Severity::class,
            'channel' => Channel::class,
            'is_active' => 'boolean',
        ];
    }

    /**
     * La regle s'applique-t-elle a un incident de ce type et de cette criticite ?
     */
    public function matches(IncidentType $type, Severity $severity): bool
    {
        return $this->is_active
            && ($this->incident_type === null || $this->incident_type === $type)
            && $severity->isAtLeast($this->min_severity);
    }
}
