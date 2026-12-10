<?php

namespace App\Modules\Sources\Http\Controllers\Api;

use App\Modules\Sources\Http\Requests\ListEventsRequest;
use App\Modules\Sources\Http\Requests\ShowEventRequest;
use App\Modules\Sources\Http\Resources\EventDetailResource;
use App\Modules\Sources\Http\Resources\EventListResource;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Services\EventListService;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Http\Resources\Json\AnonymousResourceCollection;

class EventController extends Controller
{
    public function __construct(
        private readonly EventListService $events
    ) {}

    public function index(ListEventsRequest $request): AnonymousResourceCollection
    {
        return EventListResource::collection(
            $this->events->paginate($request->validated())
        );
    }

    public function show(ShowEventRequest $request): EventDetailResource
    {
        $event = Event::query()
            ->select([
                'id',
                'external_id',
                'origin_id',
                'source_id',
                'occurred_at',
                'collected_at',
                'component',
                'environment',
                'event_type',
                'log_level',
                'severity',
                'message',
                'status',
                'source_status',
                'flags',
                'fingerprint',
                'trace_id',
            ])
            ->with('source:id,name,type')
            ->findOrFail($request->eventId());

        return new EventDetailResource($event);
    }
}
