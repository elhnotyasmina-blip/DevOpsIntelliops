<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class UserDetailTest extends TestCase
{
    use RefreshDatabase;

    public function test_guest_cannot_view_user_details(): void
    {
        $target = User::factory()->create();

        $this->getJson('/api/v1/users/'.$target->id)
            ->assertUnauthorized();
    }

    public function test_non_admin_users_cannot_view_user_details(): void
    {
        $target = User::factory()->create();

        foreach (Role::cases() as $role) {
            if ($role === Role::Admin) {
                continue;
            }

            $user = User::factory()->role($role)->create();

            $this->actingAs($user)
                ->getJson('/api/v1/users/'.$target->id)
                ->assertForbidden();
        }
    }

    public function test_user_without_role_cannot_view_user_details(): void
    {
        $user = User::factory()->create();
        $target = User::factory()->create();

        $this->actingAs($user)
            ->getJson('/api/v1/users/'.$target->id)
            ->assertForbidden();
    }

    public function test_non_admin_cannot_view_own_details(): void
    {
        $user = User::factory()->role(Role::Backend)->create();

        $this->actingAs($user)
            ->getJson('/api/v1/users/'.$user->id)
            ->assertForbidden();
    }

    public function test_admin_can_view_user_details(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $target = User::factory()->role(Role::Devops)->create([
            'created_by' => $admin->id,
            'last_login_at' => now()->subDay(),
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users/'.$target->id)
            ->assertOk()
            ->assertExactJson([
                'data' => [
                    'id' => $target->id,
                    'name' => $target->name,
                    'email' => $target->email,
                    'role' => 'DEVOPS',
                    'status' => 'ACTIVE',
                    'has_activated' => true,
                    'created_at' => $target->created_at?->toISOString(),
                    'activated_at' => $target->activated_at?->toISOString(),
                    'last_login_at' => $target->last_login_at?->toISOString(),
                    'created_by' => [
                        'id' => $admin->id,
                        'name' => $admin->name,
                    ],
                ],
            ]);
    }

    public function test_admin_can_view_own_details(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users/'.$admin->id)
            ->assertOk()
            ->assertJsonPath('data.id', $admin->id);
    }

    public function test_user_details_support_null_values(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $target = User::factory()->create([
            'role' => null,
            'created_by' => null,
            'activated_at' => null,
            'last_login_at' => null,
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users/'.$target->id)
            ->assertOk()
            ->assertJsonPath('data.role', null)
            ->assertJsonPath('data.created_by', null)
            ->assertJsonPath('data.activated_at', null)
            ->assertJsonPath('data.last_login_at', null);
    }

    public function test_admin_can_view_pending_user(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $target = User::factory()
            ->role(Role::Security)
            ->pending()
            ->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users/'.$target->id)
            ->assertOk()
            ->assertJsonPath('data.status', 'PENDING')
            ->assertJsonPath('data.has_activated', false)
            ->assertJsonPath('data.activated_at', null);
    }

    public function test_admin_can_view_inactive_user(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $target = User::factory()->inactive()->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users/'.$target->id)
            ->assertOk()
            ->assertJsonPath('data.status', 'INACTIVE')
            ->assertJsonPath('data.has_activated', true);
    }

    public function test_user_details_do_not_expose_sensitive_fields(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();
        $target = User::factory()->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users/'.$target->id)
            ->assertOk()
            ->assertJsonMissingPath('data.password')
            ->assertJsonMissingPath('data.remember_token')
            ->assertJsonMissingPath('data.token_hash')
            ->assertJsonMissingPath('data.invitation');
    }

    public function test_admin_receives_not_found_for_missing_user(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users/999999999')
            ->assertNotFound();
    }

    public function test_non_admin_cannot_detect_missing_user(): void
    {
        $user = User::factory()->role(Role::Backend)->create();

        $this->actingAs($user)
            ->getJson('/api/v1/users/999999999')
            ->assertForbidden();
    }

    public function test_non_numeric_user_identifier_is_rejected(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users/invalid-id')
            ->assertNotFound();
    }
}
