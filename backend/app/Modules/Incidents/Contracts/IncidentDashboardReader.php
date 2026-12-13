<?php

namespace App\Modules\Incidents\Contracts;

use App\Modules\Users\Contracts\HasRole;

interface IncidentDashboardReader
{
    /**
     * @return array{
     *     active_incidents: int,
     *     critical_incidents: int,
     *     pending_approvals: int,
     *     oldest_approval_minutes: int|null,
     *     incident_severity: array<string, int>,
     *     recent_incidents: list<array<string, mixed>>,
     *     pending_approval_items: list<array<string, mixed>>
     * }
     */
    public function read(HasRole $user): array;
}
