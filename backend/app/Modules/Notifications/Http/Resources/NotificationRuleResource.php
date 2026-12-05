<?php

namespace App\Modules\Notifications\Http\Resources;

use App\Modules\Notifications\Models\NotificationRule;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

/**
 * Une regle de notification, telle que le frontend l'affiche (Parametres > Regles de notification).
 * incident_type null : la regle vaut pour tous les types d'incident.
 *
 * @mixin NotificationRule
 */
class NotificationRuleResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        return [
            'id' => $this->id,
            'incident_type' => $this->incident_type?->value,
            'min_severity' => $this->min_severity->value,
            'channel' => $this->channel->value,
            'is_active' => $this->is_active,
            'created_at' => $this->created_at?->utc()->toIso8601ZuluString(),
            'updated_at' => $this->updated_at?->utc()->toIso8601ZuluString(),
        ];
    }
}
