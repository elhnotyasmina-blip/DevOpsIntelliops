<?php

namespace App\Modules\Users\Contracts;

interface ActiveUserLock
{
    /**
     * Retrieve and lock an active user inside an existing transaction.
     */
    public function lockActive(int $userId): ?HasRole;
}
