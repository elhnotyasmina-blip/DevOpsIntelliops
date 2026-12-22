<?php

namespace App\Modules\Incidents\Models;

use App\Modules\Incidents\Enums\IncidentStatus;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Support\Carbon;

/**
 * Un changement de statut d'un incident par un humain.
 * changed_by : id de l'utilisateur (module Users, pas de relation Eloquent entre modules).
 *
 * @property int $id
 * @property int $incident_id
 * @property IncidentStatus $from_status
 * @property IncidentStatus $to_status
 * @property int|null $changed_by
 * @property Carbon $changed_at
 */
#[Fillable(['incident_id', 'from_status', 'to_status', 'changed_by', 'changed_at'])]
class IncidentStatusChange extends Model
{
    public $timestamps = false;

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'from_status' => IncidentStatus::class,
            'to_status' => IncidentStatus::class,
            'changed_at' => 'datetime',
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
