<?php

namespace App\Modules\Sources\Tests\Unit;

use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class SourceModelsTest extends TestCase
{
    use RefreshDatabase;

    public function test_event_belongs_to_its_source(): void
    {
        $source = Source::factory()->create(['type' => SourceType::Trivy]);
        $event = Event::factory()->for($source)->severity(Severity::Critical)->create();

        $this->assertTrue($event->source->is($source));
        $this->assertCount(1, $source->events);
    }

    public function test_casts_return_enums(): void
    {
        $event = Event::factory()->create()->fresh();

        $this->assertNotNull($event);
        $this->assertSame(EventStatus::New, $event->status);
        $this->assertInstanceOf(Severity::class, $event->severity);
    }

    public function test_payload_is_stored_as_json(): void
    {
        $event = Event::factory()->create(['payload' => ['restarts' => 14, 'node' => 'db-02']]);

        $this->assertSame(14, $event->fresh()?->payload['restarts'] ?? null);
    }
}
