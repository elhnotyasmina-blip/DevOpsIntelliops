<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Contracts\UserDirectory;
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
}
