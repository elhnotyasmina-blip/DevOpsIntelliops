<?php

namespace Tests\Feature;

use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Contracts\NotificationDashboardReader;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Tests\TestCase;

class NotificationDashboardReaderTest extends TestCase
{
    use RefreshDatabase;

    public function test_notifications_are_scoped_to_the_recipient(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();
        $backend = User::factory()->role(Role::Backend)->create();
        $other = User::factory()->role(Role::Backend)->create();
        $withoutRole = User::factory()->create();

        $incident = Incident::factory()->create();

        $own = NotificationLog::factory()->create([
            'incident_id' => $incident->id,
            'user_id' => $backend->id,
        ]);

        NotificationLog::factory()->create([
            'incident_id' => $incident->id,
            'user_id' => $other->id,
        ]);

        NotificationLog::factory()->create([
            'incident_id' => $incident->id,
            'user_id' => null,
        ]);

        $reader = app(NotificationDashboardReader::class);

        $this->assertCount(3, $reader->recent($admin));
        $this->assertSame(
            [$own->id],
            array_column($reader->recent($backend), 'id'),
        );
        $this->assertSame([], $reader->recent($withoutRole));
    }

    public function test_recent_notifications_are_sorted_limited_and_sanitized(): void
    {
        $this->travelTo(Carbon::parse('2026-12-13 12:00:00', 'UTC'));

        $admin = User::factory()->role(Role::Admin)->create();
        $incident = Incident::factory()->create();

        $ids = [];

        for ($i = 0; $i < 7; $i++) {
            $notification = NotificationLog::factory()->create([
                'incident_id' => $incident->id,
                'created_at' => now()->subMinutes($i),
            ]);

            $ids[] = $notification->id;
        }

        $items = app(NotificationDashboardReader::class)->recent($admin);

        $this->assertSame(array_slice($ids, 0, 5), array_column($items, 'id'));

        foreach ($items as $item) {
            $this->assertArrayNotHasKey('recipient', $item);
            $this->assertArrayNotHasKey('message', $item);
            $this->assertArrayNotHasKey('error', $item);
            $this->assertArrayNotHasKey('user_id', $item);
        }
    }
}
