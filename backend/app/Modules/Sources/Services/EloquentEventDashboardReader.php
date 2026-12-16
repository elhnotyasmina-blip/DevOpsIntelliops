<?php

namespace App\Modules\Sources\Services;

use App\Modules\Sources\Contracts\EventDashboardReader;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Models\Event;
use DateTimeInterface;
use Illuminate\Support\Carbon;

class EloquentEventDashboardReader implements EventDashboardReader
{
    public function countProcessed(): int
    {
        return Event::query()
            ->whereIn('status', [
                EventStatus::Analyzed->value,
                EventStatus::Notified->value,
            ])
            ->count();
    }

    /**
     * @return list<array{date: string, count: int}>
     */
    public function dailyActivity(
        DateTimeInterface $from,
        DateTimeInterface $to,
    ): array {
        $start = Carbon::instance($from)->utc();
        $end = Carbon::instance($to)->utc();

        $activity = [];

        for (
            $day = $start->copy()->startOfDay();
            $day->lt($end);
            $day->addDay()
        ) {
            $dayStart = $day->copy();
            $dayEnd = $day->copy()->addDay();

            $lower = $dayStart->lt($start) ? $start : $dayStart;
            $upper = $dayEnd->gt($end) ? $end : $dayEnd;

            $activity[] = [
                'date' => $day->toDateString(),
                'count' => Event::query()
                    ->where('collected_at', '>=', $lower)
                    ->where('collected_at', '<', $upper)
                    ->count(),
            ];
        }

        return $activity;
    }
}
