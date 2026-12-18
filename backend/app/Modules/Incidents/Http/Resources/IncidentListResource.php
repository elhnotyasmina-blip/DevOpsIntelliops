<?php

namespace App\Modules\Incidents\Http\Resources;

use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Contracts\HasRole;
use DateTimeInterface;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Gate;

/**
 * Une ligne de la liste des incidents.
 *
 * @mixin Incident
 */
class IncidentListResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        /** @var Incident $incident */
        $incident = $this->resource;
        $user = $request->user();

        /** @var list<string> $sources */
        $sources = $incident->getAttribute('source_types') ?? [];

        return [
            'id' => $incident->id,
            'title' => $incident->title,
            'type' => $incident->type->value,
            'severity' => $incident->severity->value,
            'status' => $incident->status->value,
            'component' => $incident->component,
            'environment' => $incident->environment->value,
            // Types des sources de ses evenements (un incident peut en regrouper plusieurs)
            'sources' => $sources,
            // Une demande de validation attend une decision (en attente, pas expiree)
            'awaiting_approval' => (bool) $incident->getAttribute('awaiting_approval'),
            'first_seen_at' => self::zulu($incident->first_seen_at),
            'last_seen_at' => self::zulu($incident->last_seen_at),
            'resolved_at' => self::zulu($incident->resolved_at),
            'created_at' => self::zulu($incident->getAttribute('created_at')),
            'updated_at' => self::zulu($incident->getAttribute('updated_at')),
            // Boutons a afficher : vide si l'utilisateur ne peut pas changer le statut
            'allowed_transitions' => $user instanceof HasRole && Gate::forUser($user)->allows('update', $incident)
                ? array_map(fn (IncidentStatus $status): string => $status->value, $incident->status->allowedTransitions())
                : [],
        ];
    }

    /**
     * Date en UTC, format 2026-12-18T10:00:00Z (null si absente).
     */
    protected static function zulu(mixed $value): ?string
    {
        return $value instanceof DateTimeInterface
            ? Carbon::instance($value)->utc()->toIso8601ZuluString()
            : null;
    }
}
