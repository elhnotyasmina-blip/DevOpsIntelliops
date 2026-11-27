<?php

namespace App\Modules\Users\Tests\Unit;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Tests\TestCase;

class UserApprovalTest extends TestCase
{
    public function test_responsible_can_approve_only_for_his_role(): void
    {
        $user = User::factory()->role(Role::Security)->make();

        $this->assertTrue($user->canApproveFor(Role::Security));
        $this->assertFalse($user->canApproveFor(Role::Backend));
    }

    public function test_admin_cannot_approve(): void
    {
        $admin = User::factory()->role(Role::Admin)->make();

        foreach (Role::cases() as $role) {
            $this->assertFalse($admin->canApproveFor($role));
        }
    }

    public function test_user_without_role_cannot_approve(): void
    {
        $user = User::factory()->make();

        foreach (Role::cases() as $role) {
            $this->assertFalse($user->canApproveFor($role));
        }
    }

    public function test_six_roles_are_responsible_for_incidents(): void
    {
        $this->assertCount(6, Role::responsibles());
        $this->assertNotContains(Role::Admin, Role::responsibles());
    }
}
