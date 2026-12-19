<?php

namespace App\Modules\Notifications\Contracts;

use App\Modules\Users\Contracts\HasRole;

interface NotificationDashboardReader
{
    /**
     * Dernieres notifications visibles par l'utilisateur.
     *
     * @return list<array{
     *     id: int,
     *     incident_id: int,
     *     channel: string,
     *     subject: string|null,
     *     status: string,
     *     sent_at: string|null,
     *     created_at: string|null
     * }>
     */
    public function recent(HasRole $user): array;
}
