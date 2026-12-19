<?php

namespace App\Modules\Incidents\Http\Resources;

use App\Modules\Incidents\Models\Analysis;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Incidents\Services\ApprovalExpiration;
use App\Modules\Sources\Contracts\EventSummary;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Gate;

/**
 * Detail d'un incident : la ligne de la liste, plus l'analyse de l'agent 2, les demandes
 * de validation et les evenements (les plus recents d'abord, limites a EVENTS_LIMIT).
 *
 * @mixin Incident
 */
class IncidentDetailResource extends IncidentListResource
{
    public const EVENTS_LIMIT = 50;

    /**
     * @param  list<EventSummary>  $events
     */
    public function __construct(Incident $incident, private readonly array $events, private readonly int $eventsCount)
    {
        parent::__construct($incident);
    }

    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        /** @var Incident $incident */
        $incident = $this->resource;
        $user = $request->user();
        $expiration = app(ApprovalExpiration::class);

        /** @var Analysis|null $analysis */
        $analysis = $incident->analyses->first();

        return [
            ...parent::toArray($request),
            // Derniere analyse de l'agent 2 (null tant qu'il n'a rien envoye)
            'analysis' => $analysis === null ? null : [
                'id' => $analysis->id,
                'method' => $analysis->method->value,
                'summary' => $analysis->summary,
                'probable_cause' => $analysis->probable_cause,
                'recommendation' => $analysis->recommendation,
                'confidence' => $analysis->confidence === null ? null : (float) $analysis->confidence,
                'llm_model' => $analysis->llm_model,
                'rag_sources' => $analysis->rag_sources ?? [],
                'created_at' => self::zulu($analysis->getAttribute('created_at')),
            ],
            'approvals' => $incident->approvals->map(fn (Approval $approval): array => [
                'id' => $approval->id,
                'action' => $approval->action,
                'risk' => $approval->risk->value,
                'status' => $approval->status->value,
                'decided_by' => $approval->decided_by,
                'decided_at' => self::zulu($approval->decided_at),
                'created_at' => self::zulu($approval->getAttribute('created_at')),
                'expires_at' => self::zulu($expiration->expiresAt($approval)),
                'is_expired' => $expiration->isExpired($approval),
                'can_decide' => $user instanceof HasRole
                    && ! $expiration->isExpired($approval)
                    && Gate::forUser($user)->allows('decide', $approval),
            ])->values()->all(),
            'events_count' => $this->eventsCount,
            'events' => array_map(fn (EventSummary $event): array => [
                'id' => $event->id,
                'occurred_at' => self::zulu($event->occurredAt),
                'source' => ['type' => $event->sourceType, 'name' => $event->sourceName],
                'event_type' => $event->eventType,
                'severity' => $event->severity,
                'component' => $event->component,
                'message' => $event->message,
            ], $this->events),
        ];
    }
}
