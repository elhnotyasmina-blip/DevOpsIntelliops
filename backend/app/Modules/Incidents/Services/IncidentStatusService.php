<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Contracts\ActiveUserLock;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;

/**
 * Changement de statut d'un incident par un humain (les agents ne changent jamais un statut).
 * Passages permis : IncidentStatus::allowedTransitions(). Chaque changement est trace
 * (INCIDENT_STATUS_CHANGED) et ajoute a l'historique de l'incident (incident_status_changes),
 * dans la meme transaction : pas de changement sans trace.
 */
class IncidentStatusService
{
    public function __construct(
        private readonly AuditTrail $audit,
        private readonly ActiveUserLock $users,
    ) {}

    public function change(int $incidentId, HasRole $user, IncidentStatus $next, Request $request): Incident
    {
        return DB::transaction(function () use ($incidentId, $user, $next, $request): Incident {
            $actor = $this->users->lockActive($user->getId());

            abort_if($actor === null, 401, 'Unauthenticated.');

            // Verrou : deux personnes qui cliquent en meme temps ne changent pas le statut deux fois
            $incident = Incident::query()->lockForUpdate()->findOrFail($incidentId);

            Gate::forUser($actor)->authorize('view', $incident);
            Gate::forUser($actor)->authorize('update', $incident);

            $previous = $incident->status;

            abort_unless(
                $previous->canBecome($next),
                422,
                "Status change not allowed from {$previous->value} to {$next->value}."
            );

            $incident->status = $next;
            $incident->resolved_at = match ($next) {
                IncidentStatus::Resolved => now(),
                IncidentStatus::Open, IncidentStatus::Acknowledged => null,
                // CLOSED garde la date de resolution
                IncidentStatus::Closed => $incident->resolved_at,
            };
            $incident->save();

            // Historique visible par l'espace (la chronologie) ; l'audit ci-dessous reste reserve a l'administrateur
            $incident->statusChanges()->create([
                'from_status' => $previous,
                'to_status' => $next,
                'changed_by' => $actor->getId(),
                'changed_at' => now(),
            ]);

            $this->audit->record(AuditRecord::user(
                $actor->getId(),
                AuditAction::IncidentStatusChanged,
                $request,
                AuditSubject::Incident,
                $incident->id,
                [
                    'incident_type' => $incident->type->value,
                    'previous_status' => $previous->value,
                    'new_status' => $next->value,
                ],
            ));

            return $incident;
        });
    }
}
