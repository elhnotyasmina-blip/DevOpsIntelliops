<?php

namespace Tests\Feature;

use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditSubject;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

/**
 * Parametres > Sources : lecture pour tout utilisateur avec un role, gestion par
 * l'administrateur, chaque modification tracee, aucune source avec historique supprimee.
 */
class SourceApiTest extends TestCase
{
    use RefreshDatabase;

    private const SOURCES = '/api/v1/sources';

    private function admin(): User
    {
        return User::factory()->role(Role::Admin)->create();
    }

    // ------------------------------------------------------------------ acces

    public function test_a_guest_or_a_user_without_role_sees_nothing(): void
    {
        $source = Source::factory()->create();

        $this->getJson(self::SOURCES)->assertUnauthorized();

        $withoutRole = User::factory()->create(['role' => null]);
        $this->actingAs($withoutRole, 'web')->getJson(self::SOURCES)->assertForbidden();
        $this->actingAs($withoutRole, 'web')->getJson(self::SOURCES.'/'.$source->id)->assertForbidden();
    }

    public function test_every_role_reads_the_sources(): void
    {
        $source = Source::factory()->create(['type' => SourceType::Gitlab, 'last_event_at' => '2026-12-01 10:02:11']);

        foreach (Role::cases() as $role) {
            $user = User::factory()->role($role)->create();

            $this->actingAs($user, 'web')->getJson(self::SOURCES)
                ->assertOk()
                ->assertJsonPath('data.0.type', 'GITLAB')
                ->assertJsonPath('data.0.last_event_at', '2026-12-01T10:02:11Z');

            $this->actingAs($user, 'web')->getJson(self::SOURCES.'/'.$source->id)
                ->assertOk()
                ->assertJsonPath('data.id', $source->id);
        }
    }

    public function test_only_the_admin_manages_the_sources(): void
    {
        $source = Source::factory()->create();

        foreach (Role::responsibles() as $role) {
            $user = User::factory()->role($role)->create();

            $this->actingAs($user, 'web')
                ->postJson(self::SOURCES, ['name' => 'Jenkins', 'type' => 'JENKINS'])->assertForbidden();
            $this->actingAs($user, 'web')
                ->patchJson(self::SOURCES.'/'.$source->id, ['is_active' => false])->assertForbidden();
            $this->actingAs($user, 'web')
                ->deleteJson(self::SOURCES.'/'.$source->id)->assertForbidden();
        }

        $this->assertTrue($source->fresh()?->is_active);
        $this->assertDatabaseCount('sources', 1);
        $this->audit->assertNotRecorded(AuditAction::SourceUpdated);
    }

    // ------------------------------------------------------------------ liste

    public function test_the_list_can_be_filtered(): void
    {
        Source::factory()->create(['type' => SourceType::Gitlab, 'is_active' => true]);
        Source::factory()->create(['type' => SourceType::Trivy, 'is_active' => false]);

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::SOURCES.'?is_active=0')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.type', 'TRIVY');

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::SOURCES.'?type=GITLAB')
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.type', 'GITLAB');

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::SOURCES.'?type=gitlab')
            ->assertUnprocessable();
    }

    // ------------------------------------------------------------------ creation

    public function test_the_admin_adds_a_source_inactive_by_default(): void
    {
        $admin = $this->admin();

        $response = $this->actingAs($admin, 'web')
            ->postJson(self::SOURCES, ['name' => 'Jenkins du projet', 'type' => 'JENKINS'])
            ->assertCreated()
            ->assertJsonPath('data.type', 'JENKINS')
            ->assertJsonPath('data.is_active', false)
            ->assertJsonPath('data.last_event_at', null);

        $record = $this->audit->assertRecorded(AuditAction::SourceCreated);
        $this->assertSame((string) $admin->id, $record->actorId);
        $this->assertSame(AuditSubject::Source, $record->subjectType);
        $this->assertSame((string) $response->json('data.id'), $record->subjectId);
        $this->assertSame(['name' => 'Jenkins du projet', 'type' => 'JENKINS', 'is_active' => false], $record->details);
    }

    public function test_one_source_per_tool_and_valid_values_only(): void
    {
        Source::factory()->create(['type' => SourceType::Gitlab, 'name' => 'GitLab']);
        $admin = $this->admin();

        $this->actingAs($admin, 'web')
            ->postJson(self::SOURCES, ['name' => 'Autre GitLab', 'type' => 'GITLAB'])
            ->assertUnprocessable()->assertJsonValidationErrors(['type']);

        $this->actingAs($admin, 'web')
            ->postJson(self::SOURCES, ['name' => 'GitLab', 'type' => 'JENKINS'])
            ->assertUnprocessable()->assertJsonValidationErrors(['name']);

        $this->actingAs($admin, 'web')
            ->postJson(self::SOURCES, ['name' => 'Outil', 'type' => 'jenkins'])
            ->assertUnprocessable()->assertJsonValidationErrors(['type']);

        $this->assertDatabaseCount('sources', 1);
        $this->audit->assertNotRecorded(AuditAction::SourceCreated);
    }

    // ------------------------------------------------------------------ modification

    public function test_the_admin_pauses_a_source_and_only_the_change_is_recorded(): void
    {
        $source = Source::factory()->create(['type' => SourceType::Prometheus, 'name' => 'Prometheus', 'is_active' => true]);

        $this->actingAs($this->admin(), 'web')
            ->patchJson(self::SOURCES.'/'.$source->id, ['is_active' => false])
            ->assertOk()
            ->assertJsonPath('data.is_active', false);

        $record = $this->audit->assertRecorded(AuditAction::SourceUpdated);
        $this->assertEquals(['before' => (object) ['is_active' => true], 'after' => (object) ['is_active' => false]],
            $record->details);
    }

    public function test_the_type_of_a_source_cannot_change(): void
    {
        $source = Source::factory()->create(['type' => SourceType::Docker]);

        $this->actingAs($this->admin(), 'web')
            ->patchJson(self::SOURCES.'/'.$source->id, ['type' => 'KUBERNETES'])
            ->assertUnprocessable()->assertJsonValidationErrors(['type']);

        $this->assertSame(SourceType::Docker, $source->fresh()?->type);
    }

    public function test_a_source_is_not_changed_without_an_audit_record(): void
    {
        $source = Source::factory()->create(['is_active' => true]);
        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')
            ->patchJson(self::SOURCES.'/'.$source->id, ['is_active' => false])
            ->assertServerError();

        $this->assertTrue($source->fresh()?->is_active);
    }

    // ------------------------------------------------------------------ suppression

    public function test_the_admin_deletes_a_source_without_history(): void
    {
        $source = Source::factory()->create(['type' => SourceType::Zap, 'name' => 'ZAP']);

        $this->actingAs($this->admin(), 'web')
            ->deleteJson(self::SOURCES.'/'.$source->id)
            ->assertNoContent();

        $this->assertDatabaseMissing('sources', ['id' => $source->id]);
        $record = $this->audit->assertRecorded(AuditAction::SourceDeleted);
        $this->assertSame(['name' => 'ZAP', 'type' => 'ZAP'], $record->details);
    }

    public function test_a_source_with_events_is_kept(): void
    {
        $source = Source::factory()->create();
        Event::factory()->create(['source_id' => $source->id]);

        $this->actingAs($this->admin(), 'web')
            ->deleteJson(self::SOURCES.'/'.$source->id)
            ->assertConflict();

        $this->assertDatabaseHas('sources', ['id' => $source->id]);
        $this->audit->assertNotRecorded(AuditAction::SourceDeleted);
    }

    public function test_an_unknown_source_is_not_found(): void
    {
        $this->actingAs($this->admin(), 'web')->getJson(self::SOURCES.'/999')->assertNotFound();
    }
}
