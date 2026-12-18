<?php

namespace App\Modules\Sources\Services;

use App\Modules\Sources\Contracts\EventCatalog;
use App\Modules\Sources\Contracts\EventSummary;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use Illuminate\Database\Query\Builder;

class EloquentEventCatalog implements EventCatalog
{
    public function sourceTypes(): array
    {
        return array_map(fn (SourceType $type): string => $type->value, SourceType::cases());
    }

    public function sourceTypesByEventIds(array $eventIds): array
    {
        if ($eventIds === []) {
            return [];
        }

        /** @var array<int, string> */
        return Event::query()
            ->join('sources', 'sources.id', '=', 'events.source_id')
            ->whereIn('events.id', array_values(array_unique($eventIds)))
            ->pluck('sources.type', 'events.id')
            ->all();
    }

    public function eventIdsFromSourceType(string $sourceType): Builder
    {
        return Event::query()
            ->select('events.id')
            ->whereIn('events.source_id', Source::query()->select('id')->where('type', $sourceType))
            ->toBase();
    }

    public function summaries(array $eventIds, int $limit): array
    {
        if ($eventIds === []) {
            return [];
        }

        return Event::query()
            ->with('source:id,name,type')
            ->whereIn('id', array_values(array_unique($eventIds)))
            ->orderByDesc('occurred_at')
            ->orderByDesc('id')
            ->limit($limit)
            ->get(['id', 'source_id', 'occurred_at', 'event_type', 'severity', 'component', 'message'])
            ->map(fn (Event $event): EventSummary => new EventSummary(
                id: $event->id,
                occurredAt: $event->occurred_at,
                sourceType: $event->source->type->value,
                sourceName: $event->source->name,
                eventType: $event->event_type->value,
                severity: $event->severity->value,
                component: $event->component,
                message: $event->message,
            ))
            ->values()
            ->all();
    }
}
