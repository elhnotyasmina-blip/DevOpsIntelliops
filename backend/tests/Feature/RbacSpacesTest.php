<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

/**
 * Espaces : les listes ne contiennent que ce que l'utilisateur a le droit de voir
 * (filtres visibleTo appliques en base de donnees).
 */
class RbacSpacesTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();

        // Un incident de chaque type, chacun avec une demande de validation
        foreach (IncidentType::cases() as $type) {
            $incident = Incident::factory()->type($type)->create();
            Approval::factory()->for($incident)->create();
        }
    }

    public function test_admin_sees_every_incident(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->assertCount(count(IncidentType::cases()), Incident::visibleTo($admin)->get());
        $this->assertCount(count(IncidentType::cases()), Approval::visibleTo($admin)->get());
    }

    public function test_each_role_sees_only_the_incidents_of_its_space(): void
    {
        foreach (Role::responsibles() as $role) {
            $user = User::factory()->role($role)->create();

            $types = Incident::visibleTo($user)->get()->map(fn (Incident $incident) => $incident->type);

            $this->assertCount(1, $types, $role->value);
            $this->assertSame($role, $types->firstOrFail()->responsibleRole(), $role->value);
            $this->assertCount(1, Approval::visibleTo($user)->get(), $role->value);
        }
    }

    public function test_user_without_role_sees_nothing(): void
    {
        $user = User::factory()->create();

        $this->assertCount(0, Incident::visibleTo($user)->get());
        $this->assertCount(0, Approval::visibleTo($user)->get());
    }

    public function test_notification_history_is_limited_to_the_recipient(): void
    {
        $security = User::factory()->role(Role::Security)->create();
        $devops = User::factory()->role(Role::Devops)->create();
        $admin = User::factory()->role(Role::Admin)->create();
        $incident = Incident::query()->firstOrFail();

        NotificationLog::factory()->create(['incident_id' => $incident->id, 'user_id' => $security->id]);
        NotificationLog::factory()->create(['incident_id' => $incident->id, 'user_id' => $devops->id]);

        $this->assertCount(1, NotificationLog::visibleTo($security)->get());
        $this->assertCount(1, NotificationLog::visibleTo($devops)->get());
        $this->assertCount(2, NotificationLog::visibleTo($admin)->get());
    }
}
