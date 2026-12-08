<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Models\Approval;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Contracts\Pagination\LengthAwarePaginator;
use Illuminate\Database\Eloquent\Builder;

class ApprovalListService
{
    /**
     * @param  array<string, mixed>  $filters
     * @return LengthAwarePaginator<int, Approval>
     */
    public function paginate(HasRole $user, array $filters): LengthAwarePaginator
    {
        $query = Approval::query()
            ->select([
                'id',
                'incident_id',
                'action',
                'risk',
                'status',
                'decided_by',
                'decided_at',
                'created_at',
                'updated_at',
            ])
            ->with('incident:id,title,type,severity,status,component,environment')
            ->visibleTo($user);

        if (isset($filters['search'])) {
            $search = '%'.addcslashes(trim((string) $filters['search']), '\\%_').'%';

            $query->where(function (Builder $query) use ($search): void {
                $query->where('action', 'ilike', $search)
                    ->orWhereHas('incident', function (Builder $incident) use ($search): void {
                        $incident->where('title', 'ilike', $search);
                    });
            });
        }

        if (isset($filters['status'])) {
            $query->where('status', $filters['status']);
        }

        if (isset($filters['risk'])) {
            $query->where('risk', $filters['risk']);
        }

        if (isset($filters['incident_type'])) {
            $query->whereHas('incident', function (Builder $incident) use ($filters): void {
                $incident->where('type', $filters['incident_type']);
            });
        }

        $sortBy = $filters['sort_by'] ?? 'created_at';
        $direction = ($filters['sort_direction'] ?? 'desc') === 'asc'
            ? 'asc'
            : 'desc';

        if ($sortBy === 'risk') {
            $query->orderByRaw(
                'CASE risk
                    WHEN ? THEN 0
                    WHEN ? THEN 1
                    WHEN ? THEN 2
                    WHEN ? THEN 3
                    WHEN ? THEN 4
                    ELSE 5
                END '.$direction,
                ['INFO', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
            );
        } elseif ($sortBy === 'decided_at') {
            $query->orderByRaw('decided_at '.$direction.' NULLS LAST');
        } else {
            $query->orderBy('created_at', $direction);
        }

        return $query
            ->orderBy('id', $direction)
            ->paginate((int) ($filters['per_page'] ?? 25))
            ->appends($filters);
    }
}
