<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Contracts\ActiveUserLock;
use App\Modules\Users\Contracts\HasRole;
use App\Modules\Users\Models\User;
use Illuminate\Support\Facades\DB;
use LogicException;

class EloquentActiveUserLock implements ActiveUserLock
{
    public function lockActive(int $userId): ?HasRole
    {
        if (DB::transactionLevel() === 0) {
            throw new LogicException('An active transaction is required.');
        }

        $user = User::query()
            ->lockForUpdate()
            ->find($userId);

        return $user !== null && $user->isActive()
            ? $user
            : null;
    }
}
