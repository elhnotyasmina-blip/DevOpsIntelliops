<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class UserListTest extends TestCase
{
    use RefreshDatabase;

    public function test_guest_cannot_list_users(): void
    {
        $this->getJson('/api/v1/users')
            ->assertUnauthorized();
    }

    public function test_non_admin_roles_cannot_list_users(): void
    {
        foreach (Role::cases() as $role) {
            if ($role === Role::Admin) {
                continue;
            }

            $user = User::factory()->role($role)->create();

            $this->actingAs($user)
                ->getJson('/api/v1/users')
                ->assertForbidden();
        }
    }

    public function test_user_without_role_cannot_list_users(): void
    {
        $user = User::factory()->create();

        $this->actingAs($user)
            ->getJson('/api/v1/users')
            ->assertForbidden();
    }

    public function test_admin_can_list_users(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        User::factory()->count(3)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users')
            ->assertOk()
            ->assertJsonCount(4, 'data')
            ->assertJsonPath('meta.total', 4)
            ->assertJsonStructure([
                'data' => [
                    '*' => [
                        'id',
                        'name',
                        'email',
                        'role',
                        'status',
                        'created_at',
                        'last_login_at',
                    ],
                ],
                'meta' => [
                    'current_page',
                    'per_page',
                    'total',
                    'last_page',
                ],
                'counts' => [
                    'total',
                    'active',
                    'pending',
                    'inactive',
                ],
            ]);
    }

    public function test_list_does_not_expose_private_fields(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users')
            ->assertOk()
            ->assertJsonMissingPath('data.0.password')
            ->assertJsonMissingPath('data.0.remember_token')
            ->assertJsonMissingPath('data.0.token_hash')
            ->assertJsonMissingPath('data.0.has_activated')
            ->assertJsonMissingPath('data.0.created_by');
    }

    public function test_search_by_name_is_case_insensitive(): void
    {
        $admin = User::factory()->role(Role::Admin)->create([
            'name' => 'Administrator',
        ]);

        $user = User::factory()->create([
            'name' => 'Ahmed Amine',
            'email' => 'employee@example.com',
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users?search=AHMED')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $user->id);
    }

    public function test_search_by_email(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $user = User::factory()->create([
            'email' => 'unique.employee@example.com',
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users?search=unique.employee')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $user->id);
    }

    public function test_search_treats_wildcards_as_literal_characters(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $user = User::factory()->create([
            'name' => 'Team_One',
        ]);

        User::factory()->create([
            'name' => 'TeamXOne',
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users?search=Team_One')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $user->id);
    }

    public function test_users_can_be_filtered_by_role(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $user = User::factory()->role(Role::Devops)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users?role=DEVOPS')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $user->id);
    }

    public function test_users_without_role_can_be_filtered(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $user = User::factory()->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users?role=NONE')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $user->id)
            ->assertJsonPath('data.0.role', null);
    }

    public function test_users_can_be_filtered_by_status(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $pending = User::factory()->pending()->create();

        User::factory()->inactive()->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users?status=PENDING')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $pending->id)
            ->assertJsonPath('data.0.status', 'PENDING');
    }

    public function test_filters_can_be_combined(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $user = User::factory()
            ->role(Role::Devops)
            ->pending()
            ->create();

        User::factory()->role(Role::Devops)->active()->create();

        User::factory()->pending()->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users?role=DEVOPS&status=PENDING')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $user->id);
    }

    public function test_counts_remain_global_when_filters_are_applied(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        User::factory()->count(2)->active()->create();
        User::factory()->count(3)->pending()->create();
        User::factory()->count(2)->inactive()->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users?status=PENDING')
            ->assertOk()
            ->assertJsonPath('meta.total', 3)
            ->assertJsonPath('counts.total', 8)
            ->assertJsonPath('counts.active', 3)
            ->assertJsonPath('counts.pending', 3)
            ->assertJsonPath('counts.inactive', 2);
    }

    public function test_users_can_be_sorted_by_name(): void
    {
        $admin = User::factory()->role(Role::Admin)->create([
            'name' => 'Mariam',
        ]);

        $first = User::factory()->create([
            'name' => 'Ahmed',
        ]);

        $last = User::factory()->create([
            'name' => 'Zineb',
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users?sort_by=name&sort_direction=asc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $first->id)
            ->assertJsonPath('data.2.id', $last->id);

        $this->getJson('/api/v1/users?sort_by=name&sort_direction=desc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $last->id)
            ->assertJsonPath('data.2.id', $first->id);
    }

    public function test_default_sort_is_newest_first(): void
    {
        $admin = User::factory()->role(Role::Admin)->create([
            'created_at' => now()->subDays(3),
        ]);

        $newest = User::factory()->create([
            'created_at' => now(),
        ]);

        User::factory()->create([
            'created_at' => now()->subDay(),
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users')
            ->assertOk()
            ->assertJsonPath('data.0.id', $newest->id)
            ->assertJsonPath('data.2.id', $admin->id);
    }

    public function test_last_login_sort_places_null_values_last(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $older = User::factory()->create([
            'last_login_at' => now()->subDays(2),
        ]);

        $recent = User::factory()->create([
            'last_login_at' => now()->subHour(),
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users?sort_by=last_login_at&sort_direction=desc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $recent->id)
            ->assertJsonPath('data.1.id', $older->id)
            ->assertJsonPath('data.2.id', $admin->id);

        $this->getJson('/api/v1/users?sort_by=last_login_at&sort_direction=asc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $older->id)
            ->assertJsonPath('data.2.id', $admin->id);
    }

    public function test_users_are_paginated(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        User::factory()->count(24)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users')
            ->assertOk()
            ->assertJsonCount(10, 'data')
            ->assertJsonPath('meta.current_page', 1)
            ->assertJsonPath('meta.per_page', 10)
            ->assertJsonPath('meta.total', 25)
            ->assertJsonPath('meta.last_page', 3);

        $this->getJson('/api/v1/users?page=3')
            ->assertOk()
            ->assertJsonCount(5, 'data')
            ->assertJsonPath('meta.current_page', 3);

        $this->getJson('/api/v1/users?per_page=25')
            ->assertOk()
            ->assertJsonCount(25, 'data')
            ->assertJsonPath('meta.last_page', 1);
    }

    public function test_empty_search_results_are_returned_correctly(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users?search=nonexistent-user-xyz')
            ->assertOk()
            ->assertJsonCount(0, 'data')
            ->assertJsonPath('meta.total', 0)
            ->assertJsonPath('counts.total', 1);
    }

    public function test_search_accepts_zero(): void
    {
        $admin = User::factory()->role(Role::Admin)->create([
            'name' => 'Administrator',
            'email' => 'admin@example.com',
        ]);

        $target = User::factory()->create([
            'name' => 'Engineer 0',
            'email' => 'engineer@example.com',
        ]);

        User::factory()->create([
            'name' => 'Other Engineer',
            'email' => 'other@example.com',
        ]);

        $this->actingAs($admin)
            ->getJson('/api/v1/users?search=0')
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $target->id);
    }

    public function test_invalid_parameters_are_rejected(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();

        $this->actingAs($admin)
            ->getJson('/api/v1/users?role=INVALID&status=INVALID&sort_by=password&sort_direction=invalid&per_page=100&page=0')
            ->assertUnprocessable()
            ->assertJsonValidationErrors([
                'role',
                'status',
                'sort_by',
                'sort_direction',
                'per_page',
                'page',
            ]);
    }
}
