<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Models\NotificationRule;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditSubject;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

/**
 * Parametres > Regles de notification : l'administrateur decide qui est prevenu, sur quel
 * canal, a partir de quelle gravite ; les membres consultent. Chaque modification est tracee.
 */
class NotificationRuleApiTest extends TestCase
{
    use RefreshDatabase;

    private const RULES = '/api/v1/notifications/rules';

    private function admin(): User
    {
        return User::factory()->role(Role::Admin)->create();
    }

    // ------------------------------------------------------------------ acces

    public function test_a_guest_or_a_user_without_role_sees_nothing(): void
    {
        $this->getJson(self::RULES)->assertUnauthorized();

        $withoutRole = User::factory()->create(['role' => null]);
        $this->actingAs($withoutRole, 'web')->getJson(self::RULES)->assertForbidden();
    }

    public function test_every_role_reads_the_rules_but_only_the_admin_manages_them(): void
    {
        $rule = NotificationRule::factory()->create();

        foreach (Role::responsibles() as $role) {
            $user = User::factory()->role($role)->create();

            $this->actingAs($user, 'web')->getJson(self::RULES)->assertOk()->assertJsonCount(1, 'data');
            $this->actingAs($user, 'web')
                ->postJson(self::RULES, ['min_severity' => 'HIGH', 'channel' => 'TEAMS'])->assertForbidden();
            $this->actingAs($user, 'web')
                ->patchJson(self::RULES.'/'.$rule->id, ['is_active' => false])->assertForbidden();
            $this->actingAs($user, 'web')->deleteJson(self::RULES.'/'.$rule->id)->assertForbidden();
        }

        $this->assertDatabaseCount('notification_rules', 1);
        $this->assertTrue($rule->fresh()?->is_active);
    }

    // ------------------------------------------------------------------ liste

    public function test_filtering_by_type_also_shows_the_rules_for_all_types(): void
    {
        NotificationRule::factory()->create(['incident_type' => null, 'channel' => Channel::Dashboard, 'min_severity' => Severity::Low]);
        NotificationRule::factory()->create(['incident_type' => IncidentType::Pipeline, 'channel' => Channel::Teams]);
        NotificationRule::factory()->create(['incident_type' => IncidentType::Vulnerability, 'channel' => Channel::Email]);

        $this->actingAs($this->admin(), 'web')
            ->getJson(self::RULES.'?incident_type=PIPELINE')
            ->assertOk()
            ->assertJsonCount(2, 'data')
            ->assertJsonPath('data.0.incident_type', null)
            ->assertJsonPath('data.0.channel', 'DASHBOARD')
            ->assertJsonPath('data.1.incident_type', 'PIPELINE')
            ->assertJsonPath('data.1.channel', 'TEAMS');
    }

    // ------------------------------------------------------------------ creation

    public function test_the_admin_creates_a_rule_and_it_is_recorded(): void
    {
        $admin = $this->admin();

        $response = $this->actingAs($admin, 'web')
            ->postJson(self::RULES, ['incident_type' => 'PIPELINE', 'min_severity' => 'HIGH', 'channel' => 'TEAMS'])
            ->assertCreated()
            ->assertJsonPath('data.incident_type', 'PIPELINE')
            ->assertJsonPath('data.min_severity', 'HIGH')
            ->assertJsonPath('data.channel', 'TEAMS')
            ->assertJsonPath('data.is_active', true);

        $record = $this->audit->assertRecorded(AuditAction::NotificationRuleCreated);
        $this->assertSame((string) $admin->id, $record->actorId);
        $this->assertSame(AuditSubject::NotificationRule, $record->subjectType);
        $this->assertSame((string) $response->json('data.id'), $record->subjectId);
        $this->assertSame(
            ['incident_type' => 'PIPELINE', 'min_severity' => 'HIGH', 'channel' => 'TEAMS', 'is_active' => true],
            $record->details,
        );
    }

    public function test_a_rule_without_type_applies_to_every_incident_type(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->postJson(self::RULES, ['min_severity' => 'CRITICAL', 'channel' => 'EMAIL'])
            ->assertCreated()
            ->assertJsonPath('data.incident_type', null);
    }

    public function test_only_valid_values_are_accepted(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin, 'web')
            ->postJson(self::RULES, ['incident_type' => 'pipeline', 'min_severity' => 'URGENT', 'channel' => 'PIGEON'])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['incident_type', 'min_severity', 'channel']);

        $this->actingAs($admin, 'web')
            ->postJson(self::RULES, [])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['min_severity', 'channel']);

        // Canaux que l'agent 3 ne sait pas encore envoyer : une regle echouerait a chaque envoi
        foreach (['SLACK', 'SMS'] as $channel) {
            $this->actingAs($admin, 'web')
                ->postJson(self::RULES, ['min_severity' => 'HIGH', 'channel' => $channel])
                ->assertUnprocessable()
                ->assertJsonValidationErrors(['channel']);
        }

        $this->assertDatabaseCount('notification_rules', 0);
    }

    public function test_a_duplicate_rule_is_refused(): void
    {
        NotificationRule::factory()->create(['incident_type' => IncidentType::Pipeline, 'channel' => Channel::Teams]);
        NotificationRule::factory()->create(['incident_type' => null, 'channel' => Channel::Email]);
        $admin = $this->admin();

        // Meme type et meme canal, meme avec une autre gravite
        $this->actingAs($admin, 'web')
            ->postJson(self::RULES, ['incident_type' => 'PIPELINE', 'min_severity' => 'LOW', 'channel' => 'TEAMS'])
            ->assertUnprocessable()->assertJsonValidationErrors(['channel']);

        // "Tous les types" compte comme un type
        $this->actingAs($admin, 'web')
            ->postJson(self::RULES, ['min_severity' => 'LOW', 'channel' => 'EMAIL'])
            ->assertUnprocessable()->assertJsonValidationErrors(['channel']);

        // Meme canal, autre type : accepte
        $this->actingAs($admin, 'web')
            ->postJson(self::RULES, ['incident_type' => 'AI', 'min_severity' => 'LOW', 'channel' => 'TEAMS'])
            ->assertCreated();
    }

    // ------------------------------------------------------------------ modification

    public function test_the_admin_updates_a_rule_and_only_the_change_is_recorded(): void
    {
        $rule = NotificationRule::factory()->create([
            'incident_type' => IncidentType::Pipeline, 'min_severity' => Severity::High, 'channel' => Channel::Teams,
        ]);

        $this->actingAs($this->admin(), 'web')
            ->patchJson(self::RULES.'/'.$rule->id, ['min_severity' => 'CRITICAL'])
            ->assertOk()
            ->assertJsonPath('data.min_severity', 'CRITICAL')
            ->assertJsonPath('data.channel', 'TEAMS');

        $record = $this->audit->assertRecorded(AuditAction::NotificationRuleUpdated);
        $this->assertEquals(
            ['before' => (object) ['min_severity' => 'HIGH'], 'after' => (object) ['min_severity' => 'CRITICAL']],
            $record->details,
        );
    }

    public function test_an_update_cannot_create_a_duplicate(): void
    {
        NotificationRule::factory()->create(['incident_type' => IncidentType::Pipeline, 'channel' => Channel::Teams]);
        $rule = NotificationRule::factory()->create(['incident_type' => IncidentType::Pipeline, 'channel' => Channel::Email]);

        $this->actingAs($this->admin(), 'web')
            ->patchJson(self::RULES.'/'.$rule->id, ['channel' => 'TEAMS'])
            ->assertUnprocessable()->assertJsonValidationErrors(['channel']);

        // La regle peut garder son propre type et son propre canal
        $this->actingAs($this->admin(), 'web')
            ->patchJson(self::RULES.'/'.$rule->id, ['incident_type' => 'PIPELINE', 'channel' => 'EMAIL', 'is_active' => false])
            ->assertOk();
    }

    public function test_a_rule_is_not_changed_without_an_audit_record(): void
    {
        $rule = NotificationRule::factory()->create(['is_active' => true]);
        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')
            ->patchJson(self::RULES.'/'.$rule->id, ['is_active' => false])
            ->assertServerError();

        $this->assertTrue($rule->fresh()?->is_active);
    }

    // ------------------------------------------------------------------ suppression

    public function test_the_admin_deletes_a_rule_and_the_journal_keeps_its_content(): void
    {
        $rule = NotificationRule::factory()->create([
            'incident_type' => IncidentType::Ai, 'min_severity' => Severity::Medium, 'channel' => Channel::Teams,
        ]);

        $this->actingAs($this->admin(), 'web')->deleteJson(self::RULES.'/'.$rule->id)->assertNoContent();

        $this->assertDatabaseMissing('notification_rules', ['id' => $rule->id]);
        $record = $this->audit->assertRecorded(AuditAction::NotificationRuleDeleted);
        $this->assertSame(
            ['incident_type' => 'AI', 'min_severity' => 'MEDIUM', 'channel' => 'TEAMS', 'is_active' => true],
            $record->details,
        );
    }
}
