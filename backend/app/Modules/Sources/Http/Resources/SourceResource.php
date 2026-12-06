<?php

namespace App\Modules\Sources\Http\Resources;

use App\Modules\Sources\Models\Source;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

/**
 * Une source supervisee, telle que le frontend l'affiche (Parametres > Sources).
 * Dates en UTC terminees par Z (contrat d'echange, section 3).
 *
 * @mixin Source
 */
class SourceResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        return [
            'id' => $this->id,
            'name' => $this->name,
            'type' => $this->type->value,
            'is_active' => $this->is_active,
            // Dernier evenement recu : une source active sans evenement depuis longtemps est peut-etre en panne
            'last_event_at' => $this->last_event_at?->utc()->toIso8601ZuluString(),
            'created_at' => $this->created_at?->utc()->toIso8601ZuluString(),
            'updated_at' => $this->updated_at?->utc()->toIso8601ZuluString(),
        ];
    }
}
