<?php

namespace App\Modules\Sources\Contracts;

use DateTimeInterface;

interface EventDashboardReader
{
    /**
     * Nombre total d'evenements analyses ou notifies.
     */
    public function countProcessed(): int;

    /**
     * Nombre d'evenements collectes par jour sur une periode UTC.
     *
     * @return list<array{date: string, count: int}>
     */
    public function dailyActivity(
        DateTimeInterface $from,
        DateTimeInterface $to,
    ): array;
}
