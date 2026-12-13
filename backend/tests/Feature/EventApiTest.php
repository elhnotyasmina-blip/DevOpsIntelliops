<?php

namespace Tests\Feature;

use App\Modules\Sources\Enums\EventFlag;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\EventType;
use App\Modules\Sources\Enums\SourceStatus;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class EventApiTest extends TestCase
{
    use RefreshDatabase;

    private const EVENTS = '/api/v1/events';

    private function admin(): User
    {
        return User::factory()->role(Role::Admin)->create();
    }

    // ------------------------------------------------------------------ access

    public function test_guests_cannot_read_events(): void
    {
        $event = Event::factory()->create();

        $this->getJson(self::EVENTS)->assertUnauthorized();

        $this->getJson(self::EVENTS.'/'.$event->id)
            ->assertUnauthorized();
    }

    public function test_it_roles_cannot_read_raw_events(): void
    {
        $event = Event::factory()->create();

        foreach (Role::responsibles() as $role) {
            $user = User::factory()->role($role)->create();

            $this->actingAs($user, 'web')
                ->getJson(self::EVENTS)
                ->assertForbidden();

            $this->actingAs($user, 'web')
                ->getJson(self::EVENTS.'/'.$event->id)
                ->assertForbidden();

            $this->actingAs($user, 'web')
                ->getJson(self::EVENTS.'/999999')
                ->assertForbidden();
        }
    }

    public function test_users_without_role_cannot_read_events(): void
    {
        $event = Event::factory()->create();

        $user = User::factory()->create(['role' => null]);

        $this->actingAs($user, 'web')
            ->getJson(self::EVENTS)
            ->assertForbidden();

        $this->actingAs($user, 'web')
            ->getJson(self::EVENTS.'/'.$event->id)
            ->assertForbidden();
    }

    public function test_inactive_admin_cannot_list_events(): void
    {
        $admin = User::factory()->role(Role::Admin)->create([
            'status' => 'INACTIVE',
        ]);

        $this->actingAs($admin, 'web')
            ->getJson(self::EVENTS)
            ->assertUnauthorized();
    }

    public function test_inactive_admin_cannot_read_event_details(): void
    {
        $event = Event::factory()->create();

        $admin = User::factory()->role(Role::Admin)->create([
            'status' => 'INACTIVE',
        ]);

        $this->actingAs($admin, 'web')
            ->getJson(self::EVENTS.'/'.$event->id)
            ->assertUnauthorized();
    }

    // ------------------------------------------------------------------ list

    public function test_admin_can_read_an_empty_event_list(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS)
            ->assertOk()
            ->assertJsonCount(0, 'data')
            ->assertJsonPath('meta.total', 0)
            ->assertJsonPath('meta.per_page', 25);
    }

    public function test_admin_can_list_events_with_source_information(): void
    {
        $source = Source::factory()->create([
            'name' => 'GitLab',
            'type' => SourceType::Gitlab,
        ]);

        $event = Event::factory()->create([
            'source_id' => $source->id,
            'severity' => Severity::High,
            'status' => EventStatus::New,
            'occurred_at' => '2026-12-01 10:00:00',
            'collected_at' => '2026-12-01 10:00:05',
        ]);

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS)
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $event->id)
            ->assertJsonPath('data.0.source.id', $source->id)
            ->assertJsonPath('data.0.source.name', 'GitLab')
            ->assertJsonPath('data.0.source.type', 'GITLAB')
            ->assertJsonPath('data.0.severity', 'HIGH')
            ->assertJsonPath('data.0.status', 'NEW')
            ->assertJsonPath('data.0.occurred_at', '2026-12-01T10:00:00Z')
            ->assertJsonPath('data.0.collected_at', '2026-12-01T10:00:05Z')
            ->assertJsonPath('meta.total', 1);
    }

    // ------------------------------------------------------------------ filters

    public function test_events_can_be_filtered_individually_and_combined(): void
    {
        $trivy = Source::factory()->create([
            'type' => SourceType::Trivy,
        ]);

        $gitlab = Source::factory()->create([
            'type' => SourceType::Gitlab,
        ]);

        $expected = Event::factory()->create([
            'source_id' => $trivy->id,
            'severity' => Severity::Critical,
            'status' => EventStatus::Analyzed,
            'source_status' => SourceStatus::Firing,
            'event_type' => 'VULNERABILITY',
            'environment' => Environment::Production,
        ]);

        Event::factory()->create([
            'source_id' => $gitlab->id,
            'severity' => Severity::Low,
            'status' => EventStatus::New,
            'source_status' => SourceStatus::New,
            'event_type' => EventType::Log,
            'environment' => 'TEST',
        ]);

        $filters = [
            'source_type' => 'TRIVY',
            'severity' => 'CRITICAL',
            'status' => 'ANALYZED',
            'source_status' => 'FIRING',
            'event_type' => 'VULNERABILITY',
            'environment' => 'PRODUCTION',
        ];

        $this->actingAs($this->admin(), 'web');

        foreach ($filters as $key => $value) {
            $this->getJson(self::EVENTS.'?'.http_build_query([$key => $value]))
                ->assertOk()
                ->assertJsonCount(1, 'data')
                ->assertJsonPath('data.0.id', $expected->id);
        }

        $this->getJson(self::EVENTS.'?'.http_build_query($filters))
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $expected->id);
    }

    public function test_events_can_be_filtered_by_occurrence_date(): void
    {
        $source = Source::factory()->create();

        Event::factory()->create([
            'source_id' => $source->id,
            'occurred_at' => '2026-12-01 09:59:59',
        ]);

        $first = Event::factory()->create([
            'source_id' => $source->id,
            'occurred_at' => '2026-12-01 10:00:00',
        ]);

        $last = Event::factory()->create([
            'source_id' => $source->id,
            'occurred_at' => '2026-12-01 11:00:00',
        ]);

        Event::factory()->create([
            'source_id' => $source->id,
            'occurred_at' => '2026-12-01 11:00:01',
        ]);

        $filters = [
            'from' => '2026-12-01T10:00:00Z',
            'to' => '2026-12-01T11:00:00Z',
            'sort_by' => 'occurred_at',
            'sort_direction' => 'asc',
        ];

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS.'?'.http_build_query($filters))
            ->assertOk()
            ->assertJsonCount(2, 'data')
            ->assertJsonPath('data.0.id', $first->id)
            ->assertJsonPath('data.1.id', $last->id);
    }

    // ------------------------------------------------------------------ search

    public function test_search_matches_message_component_and_external_id(): void
    {
        $source = Source::factory()->create();

        $event = Event::factory()->create([
            'source_id' => $source->id,
            'message' => 'Pipeline execution failed',
            'component' => 'backend-api',
            'external_id' => '550e8400-e29b-41d4-a716-446655440000',
        ]);

        Event::factory()->create([
            'source_id' => $source->id,
            'message' => 'Container started',
            'component' => 'frontend',
            'external_id' => '550e8400-e29b-41d4-a716-446655440001',
        ]);

        $this->actingAs($this->admin(), 'web');

        foreach (['PIPELINE', 'BACKEND-API', $event->external_id] as $search) {
            $this->getJson(self::EVENTS.'?'.http_build_query(['search' => $search]))
                ->assertOk()
                ->assertJsonCount(1, 'data')
                ->assertJsonPath('data.0.id', $event->id);
        }
    }

    public function test_search_treats_sql_wildcards_as_literal_characters(): void
    {
        $source = Source::factory()->create();

        $expected = Event::factory()->create([
            'source_id' => $source->id,
            'message' => 'CPU usage 90% threshold_a',
        ]);

        Event::factory()->create([
            'source_id' => $source->id,
            'message' => 'CPU usage 90X thresholdXa',
        ]);

        $this->actingAs($this->admin(), 'web');

        foreach (['90%', 'threshold_a'] as $search) {
            $this->getJson(self::EVENTS.'?'.http_build_query(['search' => $search]))
                ->assertOk()
                ->assertJsonCount(1, 'data')
                ->assertJsonPath('data.0.id', $expected->id);
        }
    }

    public function test_sql_injection_search_is_treated_as_text(): void
    {
        Event::factory()->create();

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS.'?'.http_build_query([
                'search' => "' OR 1=1 --",
            ]))
            ->assertOk()
            ->assertJsonCount(0, 'data');
    }

    // ------------------------------------------------------------------ sorting

    public function test_events_are_sorted_by_severity_rank(): void
    {
        $source = Source::factory()->create();

        foreach ([
            Severity::Medium,
            Severity::Critical,
            Severity::Info,
            Severity::High,
            Severity::Low,
        ] as $severity) {
            Event::factory()->create([
                'source_id' => $source->id,
                'severity' => $severity,
            ]);
        }

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS.'?sort_by=severity&sort_direction=desc')
            ->assertOk()
            ->assertJsonPath('data.0.severity', 'CRITICAL')
            ->assertJsonPath('data.1.severity', 'HIGH')
            ->assertJsonPath('data.2.severity', 'MEDIUM')
            ->assertJsonPath('data.3.severity', 'LOW')
            ->assertJsonPath('data.4.severity', 'INFO');

        $this->getJson(self::EVENTS.'?sort_by=severity&sort_direction=asc')
            ->assertOk()
            ->assertJsonPath('data.0.severity', 'INFO')
            ->assertJsonPath('data.4.severity', 'CRITICAL');
    }

    public function test_default_sort_uses_collection_date_and_id(): void
    {
        $source = Source::factory()->create();

        $first = Event::factory()->create([
            'source_id' => $source->id,
            'collected_at' => '2026-12-01 10:00:00',
        ]);

        $second = Event::factory()->create([
            'source_id' => $source->id,
            'collected_at' => '2026-12-01 10:00:00',
        ]);

        $older = Event::factory()->create([
            'source_id' => $source->id,
            'collected_at' => '2026-12-01 09:00:00',
        ]);

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS)
            ->assertOk()
            ->assertJsonPath('data.0.id', $second->id)
            ->assertJsonPath('data.1.id', $first->id)
            ->assertJsonPath('data.2.id', $older->id);
    }

    // ------------------------------------------------------------------ pagination

    public function test_events_are_paginated(): void
    {
        $source = Source::factory()->create();

        Event::factory()->count(12)->create([
            'source_id' => $source->id,
            'severity' => Severity::High,
        ]);

        $this->actingAs($this->admin(), 'web');

        $first = $this->getJson(self::EVENTS.'?per_page=10&severity=HIGH')
            ->assertOk()
            ->assertJsonCount(10, 'data')
            ->assertJsonPath('meta.total', 12)
            ->assertJsonPath('meta.current_page', 1)
            ->assertJsonPath('meta.last_page', 2);

        $second = $this->getJson(self::EVENTS.'?per_page=10&severity=HIGH&page=2')
            ->assertOk()
            ->assertJsonCount(2, 'data')
            ->assertJsonPath('meta.current_page', 2);

        $firstIds = array_column($first->json('data'), 'id');
        $secondIds = array_column($second->json('data'), 'id');

        $this->assertSame([], array_intersect($firstIds, $secondIds));

        $this->assertStringContainsString(
            'severity=HIGH',
            (string) $first->json('links.next')
        );
    }

    // ------------------------------------------------------------------ validation

    public function test_invalid_filters_are_rejected(): void
    {
        $this->actingAs($this->admin(), 'web');

        $invalid = [
            'source_type' => 'UNKNOWN_SOURCE',
            'severity' => 'critical',
            'status' => 'INVALID',
            'source_status' => 'INVALID',
            'event_type' => 'INVALID',
            'environment' => 'INVALID',
            'sort_by' => 'payload',
            'sort_direction' => 'INVALID',
            'per_page' => 1000,
            'page' => 0,
            'from' => '2026-02-30T10:00:00Z',
            'to' => 'invalid-date',
            'search' => str_repeat('a', 256),
        ];

        foreach ($invalid as $key => $value) {
            $this->getJson(self::EVENTS.'?'.http_build_query([$key => $value]))
                ->assertUnprocessable()
                ->assertJsonValidationErrors([$key]);
        }
    }

    public function test_reversed_date_range_is_rejected(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS.'?'.http_build_query([
                'from' => '2026-12-02T00:00:00Z',
                'to' => '2026-12-01T00:00:00Z',
            ]))
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['to']);
    }

    public function test_oversized_page_and_null_byte_search_are_rejected(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS.'?page=2147483648')
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['page']);

        $this->getJson(self::EVENTS.'?search=abc%00def')
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['search']);
    }

    // ------------------------------------------------------------------ details

    public function test_admin_can_read_event_details(): void
    {
        $event = Event::factory()->create([
            'origin_id' => 'origin-123',
            'log_level' => 'ERROR',
            'fingerprint' => str_repeat('a', 64),
            'trace_id' => 'trace-123',
            'flags' => [EventFlag::from('TRUNCATED')],
        ]);

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::EVENTS.'/'.$event->id)
            ->assertOk()
            ->assertJsonPath('data.id', $event->id)
            ->assertJsonPath('data.origin_id', 'origin-123')
            ->assertJsonPath('data.log_level', 'ERROR')
            ->assertJsonPath('data.fingerprint', str_repeat('a', 64))
            ->assertJsonPath('data.trace_id', 'trace-123')
            ->assertJsonPath('data.flags.0', 'TRUNCATED');
    }

    public function test_raw_data_is_not_exposed(): void
    {
        $event = Event::factory()->create([
            'payload' => ['token' => 'test-sensitive-value'],
            'raw_ref' => 'raw/private-event.json',
        ]);

        $this->actingAs($this->admin(), 'web');

        $list = $this->getJson(self::EVENTS)->assertOk();
        $detail = $this->getJson(self::EVENTS.'/'.$event->id)->assertOk();

        $this->assertArrayNotHasKey('payload', $list->json('data.0'));
        $this->assertArrayNotHasKey('raw_ref', $list->json('data.0'));
        $this->assertArrayNotHasKey('payload', $detail->json('data'));
        $this->assertArrayNotHasKey('raw_ref', $detail->json('data'));

        $list->assertDontSee('test-sensitive-value');
        $detail->assertDontSee('test-sensitive-value');
    }

    public function test_invalid_or_unknown_event_ids_return_not_found(): void
    {
        $this->actingAs($this->admin(), 'web');

        foreach (['999999', '0', '-1', 'abc', '999999999999999999999999'] as $id) {
            $this->getJson(self::EVENTS.'/'.$id)->assertNotFound();
        }
    }
}
