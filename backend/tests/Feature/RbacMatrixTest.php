<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Notifications\Models\NotificationRule;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Support\Facades\Gate;
use Tests\TestCase;

/**
 * Matrice des droits (docs/architecture/rbac.md), verifiee via le vrai systeme
 * d'autorisation de Laravel : prouve aussi que chaque policy est bien enregistree.
 */
class RbacMatrixTest extends TestCase
{
    private function user(?Role $role): User
    {
        return $role === null
            ? User::factory()->make(['id' => 1])
            : User::factory()->role($role)->make(['id' => 1]);
    }

    /**
     * Demande de validation rattachee a un incident du type donne, sans base de donnees.
     *
     * @param  array<string, mixed>  $attributes
     */
    private function approvalFor(IncidentType $type, array $attributes = []): Approval
    {
        $approval = Approval::factory()->make(['incident_id' => null, ...$attributes]);
        $approval->setRelation('incident', Incident::factory()->type($type)->make());

        return $approval;
    }

    private function can(?Role $role, string $ability, mixed $arguments = []): bool
    {
        return Gate::forUser($this->user($role))->allows($ability, $arguments);
    }

    public function test_user_without_role_can_do_nothing(): void
    {
        $this->assertFalse($this->can(null, 'viewAny', Incident::class));
        $this->assertFalse($this->can(null, 'viewAny', Source::class));
        $this->assertFalse($this->can(null, 'viewAny', Event::class));
        $this->assertFalse($this->can(null, 'viewAny', NotificationLog::class));
        $this->assertFalse($this->can(null, 'view-audit'));
    }

    public function test_every_role_can_open_its_lists(): void
    {
        foreach (Role::cases() as $role) {
            $this->assertTrue($this->can($role, 'viewAny', Incident::class), $role->value);
            $this->assertTrue($this->can($role, 'viewAny', Source::class), $role->value);
            $this->assertTrue($this->can($role, 'viewAny', NotificationRule::class), $role->value);
        }
    }

    public function test_raw_events_are_in_the_admin_space(): void
    {
        $this->assertTrue($this->can(Role::Admin, 'viewAny', Event::class));

        foreach (Role::responsibles() as $role) {
            $this->assertFalse($this->can($role, 'viewAny', Event::class), $role->value);
        }
    }

    public function test_admin_sees_every_incident_and_each_role_only_its_own(): void
    {
        foreach (IncidentType::cases() as $type) {
            $incident = Incident::factory()->type($type)->make();

            $this->assertTrue($this->can(Role::Admin, 'view', $incident), "admin sur {$type->value}");
            $this->assertFalse($this->can(null, 'view', $incident), "sans role sur {$type->value}");

            foreach (Role::responsibles() as $role) {
                $this->assertSame(
                    $role === $type->responsibleRole(),
                    $this->can($role, 'view', $incident),
                    "{$role->value} voit un incident {$type->value}",
                );
            }
        }
    }

    public function test_approvals_follow_the_incident_space(): void
    {
        $approval = $this->approvalFor(IncidentType::Vulnerability);

        $this->assertTrue($this->can(Role::Admin, 'view', $approval));
        $this->assertTrue($this->can(Role::Security, 'view', $approval));
        $this->assertFalse($this->can(Role::Devops, 'view', $approval));
    }

    public function test_notification_history_shows_only_what_was_sent_to_the_user(): void
    {
        $mine = NotificationLog::factory()->make(['incident_id' => 1, 'user_id' => 1]);
        $other = NotificationLog::factory()->make(['incident_id' => 1, 'user_id' => 2]);

        $this->assertTrue($this->can(Role::Security, 'view', $mine));
        $this->assertFalse($this->can(Role::Security, 'view', $other));
        $this->assertTrue($this->can(Role::Admin, 'view', $other));
    }

    public function test_only_admin_manages_the_platform(): void
    {
        $this->assertTrue($this->can(Role::Admin, 'create', Source::class));
        $this->assertTrue($this->can(Role::Admin, 'create', NotificationRule::class));
        $this->assertTrue($this->can(Role::Admin, 'viewAny', User::class));
        $this->assertTrue($this->can(Role::Admin, 'view-audit'));

        foreach (Role::responsibles() as $role) {
            $this->assertFalse($this->can($role, 'create', Source::class), $role->value);
            $this->assertFalse($this->can($role, 'create', NotificationRule::class), $role->value);
            $this->assertFalse($this->can($role, 'viewAny', User::class), $role->value);
            $this->assertFalse($this->can($role, 'view-audit'), $role->value);
        }
    }

    public function test_admin_cannot_change_his_own_role_or_delete_himself(): void
    {
        $admin = User::factory()->role(Role::Admin)->make(['id' => 1]);
        $other = User::factory()->role(Role::Security)->make(['id' => 2]);

        $this->assertTrue(Gate::forUser($admin)->allows('assignRole', $other));
        $this->assertFalse(Gate::forUser($admin)->allows('assignRole', $admin));
        $this->assertFalse(Gate::forUser($admin)->allows('delete', $admin));
    }

    public function test_user_sees_his_own_profile_only(): void
    {
        $user = User::factory()->role(Role::Backend)->make(['id' => 1]);
        $other = User::factory()->role(Role::Frontend)->make(['id' => 2]);

        $this->assertTrue(Gate::forUser($user)->allows('view', $user));
        $this->assertFalse(Gate::forUser($user)->allows('view', $other));
    }

    public function test_only_admin_and_responsible_role_update_an_incident(): void
    {
        $incident = Incident::factory()->type(IncidentType::Vulnerability)->make();

        $this->assertTrue($this->can(Role::Admin, 'update', $incident));
        $this->assertTrue($this->can(Role::Security, 'update', $incident));
        $this->assertFalse($this->can(Role::Backend, 'update', $incident));
        $this->assertFalse($this->can(Role::Devops, 'update', $incident));
    }

    public function test_only_responsible_role_decides_a_pending_approval(): void
    {
        $approval = $this->approvalFor(IncidentType::Pipeline);

        $this->assertTrue($this->can(Role::Devops, 'decide', $approval));
        $this->assertFalse($this->can(Role::Admin, 'decide', $approval));
        $this->assertFalse($this->can(Role::Security, 'decide', $approval));
        $this->assertFalse($this->can(null, 'decide', $approval));
    }

    public function test_an_already_decided_approval_cannot_be_decided_again(): void
    {
        $approval = $this->approvalFor(IncidentType::Pipeline, ['status' => ApprovalStatus::Approved]);

        $this->assertFalse($this->can(Role::Devops, 'decide', $approval));
    }

    public function test_each_incident_type_is_decided_by_its_own_role_only(): void
    {
        foreach (IncidentType::cases() as $type) {
            $approval = $this->approvalFor($type);

            foreach (Role::cases() as $role) {
                $this->assertSame(
                    $role === $type->responsibleRole(),
                    $this->can($role, 'decide', $approval),
                    "{$role->value} sur un incident {$type->value}",
                );
            }
        }
    }
}
