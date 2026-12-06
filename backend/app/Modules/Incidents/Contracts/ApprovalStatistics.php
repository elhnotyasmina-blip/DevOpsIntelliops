<?php

namespace App\Modules\Incidents\Contracts;

use DateTimeInterface;

interface ApprovalStatistics
{
    /**
     * @return array{
     *     approved_actions: int,
     *     rejected_actions: int
     * }
     */
    public function forUser(
        int $userId,
        ?DateTimeInterface $from = null,
        ?DateTimeInterface $to = null,
    ): array;
}
