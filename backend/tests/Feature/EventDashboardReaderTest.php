<?php

namespace Tests\Feature;

use App\Modules\Sources\Contracts\EventDashboardReader;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Models\Event;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Tests\TestCase;

class EventDashboardReaderTest extends TestCase
{
    use RefreshDatabase;

    public function test_empty_database_returns_zero(): void
    {
        $this->assertSame(0, app(EventDashboardReader::class)->countProcessed());
    }

    public function test_only_processed_events_are_counted(): void
    {
        Event::factory()->count(2)->create(['status' => EventStatus::Analyzed]);
        Event::factory()->create(['status' => EventStatus::Notified]);
        Event::factory()->count(4)->create(['status' => EventStatus::New]);

        $this->assertSame(3, app(EventDashboardReader::class)->countProcessed());
    }

    public function test_daily_activity_respects_utc_boundaries_and_empty_days(): void
    {
        $from = Carbon::parse('2026-12-07 00:00:00', 'UTC');
        $to = Carbon::parse('2026-12-14 00:00:00', 'UTC');

        foreach ([
            $from->copy()->subSecond(),
            $from->copy(),
            $from->copy()->addHours(12),
            $from->copy()->addDays(2),
            $to->copy()->subSecond(),
            $to->copy(),
        ] as $date) {
            Event::factory()->create([
                'occurred_at' => $date->copy()->subSeconds(5),
                'collected_at' => $date,
            ]);
        }

        $this->assertSame([
            ['date' => '2026-12-07', 'count' => 2],
            ['date' => '2026-12-08', 'count' => 0],
            ['date' => '2026-12-09', 'count' => 1],
            ['date' => '2026-12-10', 'count' => 0],
            ['date' => '2026-12-11', 'count' => 0],
            ['date' => '2026-12-12', 'count' => 0],
            ['date' => '2026-12-13', 'count' => 1],
        ], app(EventDashboardReader::class)->dailyActivity($from, $to));
    }
}
