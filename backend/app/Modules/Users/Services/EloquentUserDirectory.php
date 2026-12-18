<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Contracts\UserDirectory;
use App\Modules\Users\Contracts\UserProfile;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;

class EloquentUserDirectory implements UserDirectory
{
    public function namesByIds(array $ids): array
    {
        if ($ids === []) {
            return [];
        }

        // Une seule requete pour toute une page du journal
        /** @var array<int, string> */
        return User::query()
            ->whereIn('id', array_values(array_unique($ids)))
            ->pluck('name', 'id')
            ->all();
    }

    public function profilesByIds(array $ids): array
    {
        if ($ids === []) {
            return [];
        }

        // Une seule requete pour toute une page du journal
        return User::query()
            ->whereIn('id', array_values(array_unique($ids)))
            ->get(['id', 'name', 'email', 'role'])
            ->mapWithKeys(fn (User $user): array => [
                $user->id => new UserProfile($user->name, $user->email, $user->role),
            ])
            ->all();
    }

    public function idsMatching(?string $search, ?Role $role): array
    {
        $query = User::query();

        if ($search !== null && $search !== '') {
            // % et _ tapes par l'utilisateur sont cherches tels quels
            $pattern = '%'.addcslashes($search, '\\%_').'%';
            $query->where(fn ($q) => $q->whereLike('name', $pattern)->orWhereLike('email', $pattern));
        }

        if ($role !== null) {
            $query->where('role', $role);
        }

        /** @var list<int> */
        return $query->orderBy('id')->pluck('id')->map(fn (mixed $id): int => (int) $id)->values()->all();
    }
}
