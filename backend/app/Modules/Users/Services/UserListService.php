<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Pagination\LengthAwarePaginator;

class UserListService
{
    /**
     * @param  array<string, mixed>  $filters
     * @return LengthAwarePaginator<int, User>
     */
    public function paginate(array $filters): LengthAwarePaginator
    {
        return $this->query($filters)->paginate(
            perPage: (int) ($filters['per_page'] ?? 10),
            page: (int) ($filters['page'] ?? 1),
        );
    }

    /**
     * @param  array<string, mixed>  $filters
     * @return Builder<User>
     */
    public function query(array $filters): Builder
    {
        $query = User::query();

        if (isset($filters['search']) && trim((string) $filters['search']) !== '') {
            $search = addcslashes(
                trim((string) $filters['search']),
                '\\%_'
            );

            $pattern = '%'.$search.'%';

            $query->where(function (Builder $query) use ($pattern): void {
                $query->where('name', 'ilike', $pattern)
                    ->orWhere('email', 'ilike', $pattern);
            });
        }

        if (isset($filters['role'])) {
            if ($filters['role'] === 'NONE') {
                $query->whereNull('role');
            } else {
                $query->where('role', $filters['role']);
            }
        }

        if (isset($filters['status'])) {
            $query->where('status', $filters['status']);
        }

        $sortBy = match ($filters['sort_by'] ?? 'created_at') {
            'name' => 'name',
            'last_login_at' => 'last_login_at',
            default => 'created_at',
        };

        $direction = ($filters['sort_direction'] ?? 'desc') === 'asc'
            ? 'asc'
            : 'desc';

        if ($sortBy === 'last_login_at') {
            $query->orderByRaw(
                'last_login_at '.$direction.' NULLS LAST'
            );
        } else {
            $query->orderBy($sortBy, $direction);
        }

        $query->orderBy('id', $direction);

        return $query;
    }

    /**
     * @return array{total: int, active: int, pending: int, inactive: int}
     */
    public function counts(): array
    {
        $counts = User::query()
            ->selectRaw('status, COUNT(*) AS total')
            ->groupBy('status')
            ->pluck('total', 'status');

        $active = (int) $counts->get(UserStatus::Active->value, 0);
        $pending = (int) $counts->get(UserStatus::Pending->value, 0);
        $inactive = (int) $counts->get(UserStatus::Inactive->value, 0);

        return [
            'total' => $active + $pending + $inactive,
            'active' => $active,
            'pending' => $pending,
            'inactive' => $inactive,
        ];
    }
}
