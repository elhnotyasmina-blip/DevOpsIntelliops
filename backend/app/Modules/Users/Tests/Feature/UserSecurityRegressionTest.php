<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Auth\Notifications\ResetPassword;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Tests\TestCase;

class UserSecurityRegressionTest extends TestCase
{
    use RefreshDatabase;

    private const CURRENT = 'CurrentPassword2026';

    private const NEW = 'BrandNewPassword2027';

    protected function setUp(): void
    {
        parent::setUp();

        Notification::fake();

        config(['sanctum.stateful' => ['localhost:8080']]);

        $this->withHeader('Origin', 'http://localhost:8080');
    }

    private function member(): User
    {
        return User::factory()->active()->create([
            'role' => Role::Backend,
            'password' => self::CURRENT,
        ]);
    }

    private function changePassword(User $user): void
    {
        $this->actingAs($user, 'web')
            ->putJson('/api/v1/users/me/password', [
                'current_password' => self::CURRENT,
                'password' => self::NEW,
                'password_confirmation' => self::NEW,
            ])->assertOk();
    }

    public function test_password_change_invalidates_previous_reset_token(): void
    {
        $user = $this->member();
        $token = Password::createToken($user);

        $this->assertTrue(Password::tokenExists($user, $token));

        $this->changePassword($user);

        $this->assertFalse(Password::tokenExists($user, $token));

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'AnotherPassword2028',
            'password_confirmation' => 'AnotherPassword2028',
        ])->assertUnprocessable();

        $this->assertTrue(
            Hash::check(self::NEW, $user->refresh()->password)
        );
    }

    public function test_failed_password_change_preserves_reset_token(): void
    {
        $user = $this->member();
        $token = Password::createToken($user);

        $this->audit->failNextWrites();

        $this->actingAs($user, 'web')
            ->putJson('/api/v1/users/me/password', [
                'current_password' => self::CURRENT,
                'password' => self::NEW,
                'password_confirmation' => self::NEW,
            ])->assertServerError();

        $this->assertTrue(Password::tokenExists($user, $token));

        $this->assertTrue(
            Hash::check(self::CURRENT, $user->refresh()->password)
        );
    }

    public function test_old_password_is_rejected_after_password_change(): void
    {
        $user = $this->member();

        $this->changePassword($user);

        $this->postJson('/api/v1/users/logout')->assertOk();

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => self::CURRENT,
        ])->assertUnauthorized();

        $this->assertGuest('web');
    }

    public function test_new_password_is_accepted_after_password_change(): void
    {
        $user = $this->member();

        $this->changePassword($user);

        $this->postJson('/api/v1/users/logout')->assertOk();

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => self::NEW,
        ])->assertOk();

        $this->assertAuthenticatedAs($user, 'web');
    }

    public function test_repeated_public_reset_request_sends_only_one_notification(): void
    {
        $user = $this->member();

        $data = ['email' => $user->email];

        $this->postJson('/api/v1/users/forgot-password', $data)
            ->assertOk();

        $this->postJson('/api/v1/users/forgot-password', $data)
            ->assertOk();

        Notification::assertSentToTimes(
            $user,
            ResetPassword::class,
            1,
        );
    }

    public function test_out_of_range_user_detail_identifier_is_rejected(): void
    {
        $admin = User::factory()->active()->role(Role::Admin)->create();

        $this->actingAs($admin, 'web')
            ->getJson('/api/v1/users/999999999999999999999999')
            ->assertNotFound();
    }

    public function test_zero_user_detail_identifier_is_rejected(): void
    {
        $admin = User::factory()->active()->role(Role::Admin)->create();

        $this->actingAs($admin, 'web')
            ->getJson('/api/v1/users/0')
            ->assertNotFound();
    }

    public function test_out_of_range_page_is_rejected(): void
    {
        $admin = User::factory()->active()->role(Role::Admin)->create();

        $this->actingAs($admin, 'web')
            ->getJson('/api/v1/users?page=2147483648')
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['page']);
    }

    public function test_search_containing_null_byte_is_rejected(): void
    {
        $admin = User::factory()->active()->role(Role::Admin)->create();

        $this->actingAs($admin, 'web')
            ->getJson('/api/v1/users?search=abc%00def')
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['search']);
    }

    public function test_export_search_containing_null_byte_is_rejected(): void
    {
        $admin = User::factory()->active()->role(Role::Admin)->create();

        $this->actingAs($admin, 'web')
            ->getJson('/api/v1/users/export?search=abc%00def')
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['search']);
    }

    public function test_inactive_member_is_rejected_before_role_authorization(): void
    {
        $user = User::factory()->inactive()->role(Role::Backend)->create();

        $this->actingAs($user, 'web')
            ->getJson('/api/v1/users')
            ->assertUnauthorized();

        $this->assertGuest('web');
    }

    public function test_out_of_range_resend_identifier_is_rejected(): void
    {
        $admin = User::factory()->active()->role(Role::Admin)->create();

        $this->actingAs($admin, 'web')
            ->postJson('/api/v1/users/999999999999999999999999/resend-invitation')
            ->assertNotFound();

        Notification::assertNothingSent();
    }

    public function test_out_of_range_cancel_identifier_is_rejected(): void
    {
        $admin = User::factory()->active()->role(Role::Admin)->create();

        $this->actingAs($admin, 'web')
            ->postJson('/api/v1/users/999999999999999999999999/cancel-invitation')
            ->assertNotFound();

        Notification::assertNothingSent();
    }
}
