<?php

namespace App\Modules\Incidents\Http\Controllers\Api;

use App\Modules\Incidents\Http\Requests\ChangeIncidentStatusRequest;
use App\Modules\Incidents\Http\Requests\IncidentRequest;
use App\Modules\Incidents\Http\Requests\ListIncidentsRequest;
use App\Modules\Incidents\Http\Resources\IncidentDetailResource;
use App\Modules\Incidents\Http\Resources\IncidentListResource;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Incidents\Services\IncidentListService;
use App\Modules\Incidents\Services\IncidentStatusService;
use App\Modules\Incidents\Services\IncidentTimeline;
use App\Modules\Sources\Contracts\EventCatalog;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\AnonymousResourceCollection;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;

/**
 * Page Incidents : liste et compteurs de l'espace de l'utilisateur, detail d'un incident,
 * et changement de statut par un humain (l'administrateur, ou un membre du role responsable).
 */
class IncidentController
{
    public function __construct(
        private readonly IncidentListService $list,
        private readonly IncidentStatusService $status,
        private readonly EventCatalog $events,
    ) {}

    public function index(ListIncidentsRequest $request): AnonymousResourceCollection
    {
        return IncidentListResource::collection($this->list->paginate($this->user($request), $request->validated()));
    }

    public function summary(Request $request): JsonResponse
    {
        return response()->json(['data' => $this->list->summary($this->user($request))]);
    }

    public function show(IncidentRequest $request): IncidentDetailResource
    {
        $incident = Incident::query()->findOrFail($request->incidentId());

        Gate::authorize('view', $incident);

        return $this->detail($incident);
    }

    /**
     * Chronologie du traitement : 6 etapes, toujours dans le meme ordre.
     */
    public function timeline(IncidentRequest $request, IncidentTimeline $timeline): JsonResponse
    {
        $incident = Incident::query()->findOrFail($request->incidentId());

        Gate::authorize('view', $incident);

        return response()->json(['data' => [
            'incident_id' => $incident->id,
            'stages' => $timeline->stages($incident),
        ]]);
    }

    public function changeStatus(ChangeIncidentStatusRequest $request): IncidentDetailResource
    {
        $incident = $this->status->change($request->incidentId(), $this->user($request), $request->newStatus(), $request);

        return $this->detail($incident);
    }

    private function detail(Incident $incident): IncidentDetailResource
    {
        $incident->load([
            'analyses' => fn ($query) => $query->latest('id')->limit(1),
            'approvals' => fn ($query) => $query->latest('id'),
        ]);
        $incident->loadExists(['approvals as awaiting_approval' => fn ($approvals) => $approvals->awaitingDecision()]);
        $this->list->attachSources(new Collection([$incident]));

        $eventIds = DB::table('incident_events')
            ->where('incident_id', $incident->id)
            ->pluck('event_id')
            ->map(fn (mixed $id): int => (int) $id)
            ->values()
            ->all();

        return new IncidentDetailResource(
            $incident,
            $this->events->summaries($eventIds, IncidentDetailResource::EVENTS_LIMIT),
            count($eventIds),
        );
    }

    private function user(Request $request): HasRole
    {
        $user = $request->user();

        abort_unless($user instanceof HasRole, 403);

        return $user;
    }
}
