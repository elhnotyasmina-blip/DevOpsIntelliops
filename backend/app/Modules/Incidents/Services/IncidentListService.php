<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Sources\Contracts\EventCatalog;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Enums\Severity;
use Illuminate\Contracts\Pagination\LengthAwarePaginator;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Support\Facades\DB;

/**
 * Liste des incidents de l'espace de l'utilisateur (visibleTo), et compteurs de la page.
 */
class IncidentListService
{
    public function __construct(private readonly EventCatalog $events) {}

    /**
     * @param  array<string, mixed>  $filters  voir ListIncidentsRequest
     * @return LengthAwarePaginator<int, Incident>
     */
    public function paginate(HasRole $user, array $filters): LengthAwarePaginator
    {
        $query = Incident::query()
            ->visibleTo($user)
            ->withExists(['approvals as awaiting_approval' => fn ($approvals) => $approvals->awaitingDecision()]);

        if (isset($filters['search'])) {
            $this->search($query, trim((string) $filters['search']));
        }
        if (isset($filters['state'])) {
            $query->whereIn('status', $filters['state'] === 'open' ? IncidentStatus::active() : IncidentStatus::finished());
        }
        foreach (['status', 'severity', 'type', 'environment'] as $column) {
            if (isset($filters[$column])) {
                $query->where($column, $filters[$column]);
            }
        }
        if (isset($filters['source'])) {
            $query->whereIn('id', DB::table('incident_events')
                ->select('incident_id')
                ->whereIn('event_id', $this->events->eventIdsFromSourceType((string) $filters['source'])));
        }
        if (isset($filters['awaiting_approval'])) {
            filter_var($filters['awaiting_approval'], FILTER_VALIDATE_BOOLEAN)
                ? $query->awaitingApproval()
                : $query->whereNot(fn (Builder $q) => $q->awaitingApproval());
        }

        $direction = ($filters['sort_direction'] ?? 'desc') === 'asc' ? 'asc' : 'desc';
        $sortBy = $filters['sort_by'] ?? 'updated_at';

        if ($sortBy === 'severity') {
            $query->orderByRaw(
                'CASE severity WHEN ? THEN 1 WHEN ? THEN 2 WHEN ? THEN 3 WHEN ? THEN 4 ELSE 0 END '.$direction,
                [Severity::Low->value, Severity::Medium->value, Severity::High->value, Severity::Critical->value],
            );
        } elseif ($sortBy !== 'id') {
            $query->orderBy((string) $sortBy, $direction);
        }

        $page = $query
            ->orderBy('id', $direction)
            ->paginate((int) ($filters['per_page'] ?? 25))
            ->appends($filters);

        $this->attachSources(new Collection($page->items()));

        return $page;
    }

    /**
     * Compteurs du bandeau et des onglets, pour l'espace de l'utilisateur (sans filtre).
     *
     * @return array{open: int, closed: int, open_by_severity: array<string, int>, awaiting_approval: int}
     */
    public function summary(HasRole $user): array
    {
        $byStatusAndSeverity = Incident::query()
            ->visibleTo($user)
            ->selectRaw('status, severity, COUNT(*) AS total')
            ->groupBy('status', 'severity')
            ->toBase()
            ->get();

        $active = array_map(fn (IncidentStatus $status): string => $status->value, IncidentStatus::active());
        $bySeverity = array_fill_keys(
            array_map(fn (Severity $severity): string => $severity->value, array_reverse(Severity::forIncident())),
            0,
        );
        $open = 0;
        $closed = 0;

        foreach ($byStatusAndSeverity as $row) {
            $total = (int) $row->total;

            if (in_array($row->status, $active, true)) {
                $open += $total;
                if (array_key_exists($row->severity, $bySeverity)) {
                    $bySeverity[$row->severity] += $total;
                }
            } else {
                $closed += $total;
            }
        }

        return [
            'open' => $open,
            'closed' => $closed,
            'open_by_severity' => $bySeverity,
            'awaiting_approval' => Incident::query()->visibleTo($user)->awaitingApproval()->count(),
        ];
    }

    /**
     * Types de source des evenements de chaque incident (attribut source_types, lecture seule).
     *
     * @param  Collection<int, Incident>  $incidents
     */
    public function attachSources(Collection $incidents): void
    {
        if ($incidents->isEmpty()) {
            return;
        }

        $links = DB::table('incident_events')
            ->whereIn('incident_id', $incidents->modelKeys())
            ->get(['incident_id', 'event_id']);

        $types = $this->events->sourceTypesByEventIds(
            $links->pluck('event_id')->map(fn (mixed $id): int => (int) $id)->values()->all()
        );

        $byIncident = [];
        foreach ($links as $link) {
            $type = $types[(int) $link->event_id] ?? null;
            if ($type !== null) {
                $byIncident[(int) $link->incident_id][$type] = true;
            }
        }

        foreach ($incidents as $incident) {
            $sources = array_keys($byIncident[$incident->id] ?? []);
            sort($sources);
            $incident->setAttribute('source_types', $sources);
        }
    }

    /**
     * Numero (12, INC-12, INC-00012), composant ou titre, sans tenir compte des majuscules.
     *
     * @param  Builder<Incident>  $query
     */
    private function search(Builder $query, string $search): void
    {
        $pattern = '%'.addcslashes($search, '\\%_').'%';
        $number = preg_match('/^(?:INC-?)?0*(\d{1,18})$/i', $search, $matches) === 1 ? (int) $matches[1] : null;

        $query->where(function (Builder $query) use ($pattern, $number): void {
            $query->whereLike('component', $pattern)->orWhereLike('title', $pattern);

            if ($number !== null) {
                $query->orWhere('id', $number);
            }
        });
    }
}
