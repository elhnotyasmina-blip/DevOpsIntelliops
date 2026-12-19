<?php

namespace App\Modules\Sources\Tests\Unit;

use App\Modules\Sources\Enums\EventFlag;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\SourceStatus;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Shared\Enums\Severity;
use Illuminate\Database\UniqueConstraintViolationException;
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

    public function test_only_one_source_per_type(): void
    {
        Source::factory()->create(['type' => SourceType::Gitlab]);

        $this->expectException(UniqueConstraintViolationException::class);

        Source::factory()->create(['type' => SourceType::Gitlab, 'name' => 'GITLAB-2']);
    }

    public function test_factory_never_creates_two_sources_of_the_same_type(): void
    {
        foreach (SourceType::cases() as $_) {
            Source::factory()->create();
        }

        $this->assertSame(count(SourceType::cases()), Source::query()->distinct()->count('type'));
    }

    public function test_casts_return_enums(): void
    {
        $event = Event::factory()->create()->fresh();

        $this->assertNotNull($event);
        $this->assertSame(EventStatus::New, $event->status);
        $this->assertInstanceOf(Severity::class, $event->severity);
    }

    public function test_contract_fields_are_stored(): void
    {
        $event = Event::factory()->create([
            'origin_id' => 'gitlab-pipeline-98765',
            'source_status' => SourceStatus::Firing,
            'flags' => [EventFlag::Truncated, EventFlag::SuspectedInjection],
            'raw_ref' => 'raw/2026/10/05/abc.json',
            'trace_id' => 'abc123',
        ])->fresh();

        $this->assertNotNull($event);
        $this->assertSame('gitlab-pipeline-98765', $event->origin_id);
        $this->assertSame(SourceStatus::Firing, $event->source_status);
        $this->assertEquals([EventFlag::Truncated, EventFlag::SuspectedInjection], $event->flags->all());
        $this->assertSame('raw/2026/10/05/abc.json', $event->raw_ref);
        $this->assertSame('abc123', $event->trace_id);
        $this->assertTrue($event->collected_at->isAfter($event->occurred_at));
    }

    public function test_new_event_has_no_flags_and_new_source_status_by_default(): void
    {
        $event = new Event;

        $this->assertSame(SourceStatus::New, $event->source_status);
        $this->assertCount(0, $event->flags);
    }

    public function test_same_source_cannot_send_the_same_origin_id_twice(): void
    {
        $source = Source::factory()->create();
        Event::factory()->for($source)->create(['origin_id' => 'alert-42']);

        $this->expectException(UniqueConstraintViolationException::class);

        Event::factory()->for($source)->create(['origin_id' => 'alert-42']);
    }

    public function test_two_sources_can_use_the_same_origin_id(): void
    {
        Event::factory()->create(['origin_id' => 'alert-42']);
        Event::factory()->create(['origin_id' => 'alert-42']);

        $this->assertSame(2, Event::where('origin_id', 'alert-42')->count());
    }

    public function test_payload_is_stored_as_json(): void
    {
        $event = Event::factory()->create(['payload' => ['restarts' => 14, 'node' => 'db-02']]);

        $this->assertSame(14, $event->fresh()?->payload['restarts'] ?? null);
    }
}
