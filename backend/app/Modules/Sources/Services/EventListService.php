<?php

namespace App\Modules\Sources\Services;

use App\Modules\Sources\Models\Event;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Pagination\LengthAwarePaginator;
use Illuminate\Support\Carbon;

class EventListService
{
    /**
     * @param  array<string, mixed>  $filters
     * @return Builder<Event>
     */
    public function query(array $filters): Builder
    {
        $query = Event::query()
            ->select([
                'id',
                'external_id',
                'source_id',
                'occurred_at',
                'collected_at',
                'component',
                'environment',
                'event_type',
                'severity',
                'message',
                'status',
                'source_status',
                'flags',
            ])
            ->with('source:id,name,type');

        foreach ([
            'severity',
            'status',
            'source_status',
            'event_type',
            'environment',
        ] as $column) {
            if (isset($filters[$column])) {
                $query->where($column, $filters[$column]);
            }
        }

        if (isset($filters['source_type'])) {
            $query->whereHas('source', function (Builder $source) use ($filters): void {
                $source->where('type', $filters['source_type']);
            });
        }

        if (isset($filters['search'])) {
            $search = '%'.addcslashes(trim((string) $filters['search']), '\\%_').'%';

            $query->where(function (Builder $events) use ($search): void {
                $events->where('message', 'ilike', $search)
                    ->orWhere('component', 'ilike', $search)
                    ->orWhere('external_id', 'ilike', $search);
            });
        }

        if (isset($filters['from'])) {
            $query->where(
                'occurred_at',
                '>=',
                Carbon::parse((string) $filters['from'], 'UTC')
                    ->utc()->format('Y-m-d H:i:s')
            );
        }

        if (isset($filters['to'])) {
            $query->where(
                'occurred_at',
                '<=',
                Carbon::parse((string) $filters['to'], 'UTC')
                    ->utc()->format('Y-m-d H:i:s')
            );
        }

        $sortBy = $filters['sort_by'] ?? 'collected_at';
        $direction = ($filters['sort_direction'] ?? 'desc') === 'asc'
            ? 'asc'
            : 'desc';

        if ($sortBy === 'severity') {
            $clauses = [];
            $bindings = [];

            foreach (Severity::cases() as $severity) {
                $clauses[] = 'WHEN ? THEN ?';
                $bindings[] = $severity->value;
                $bindings[] = $severity->rank();
            }

            $expression = 'CASE severity '.implode(' ', $clauses).' ELSE -1 END';

            $query->orderByRaw($expression.' '.$direction, $bindings);
        } else {
            $column = $sortBy === 'occurred_at'
                ? 'occurred_at'
                : 'collected_at';

            $query->orderBy($column, $direction);
        }

        return $query->orderBy('id', $direction);
    }

    /**
     * @param  array<string, mixed>  $filters
     * @return LengthAwarePaginator<int, Event>
     */
    public function paginate(array $filters): LengthAwarePaginator
    {
        return $this->query($filters)
            ->paginate(
                (int) ($filters['per_page'] ?? 25),
                ['*'],
                'page',
                (int) ($filters['page'] ?? 1)
            )
            ->appends($filters);
    }
}
