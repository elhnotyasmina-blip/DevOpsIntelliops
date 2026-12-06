<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use Illuminate\Auth\Notifications\ResetPassword;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Tests\TestCase;

class UserAccessSecurityTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();

        config([
            'sanctum.stateful' => ['localhost:8080'],
        ]);

        $this->withHeader('Origin', 'http://localhost:8080');
    }

    public function test_active_user_can_login(): void
    {
        $user = User::factory()->active()->create([
            'password' => 'password',
        ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])->assertOk();

        $this->assertAuthenticatedAs($user, 'web');
    }

    public function test_pending_user_cannot_login(): void
    {
        $user = User::factory()->pending()->create([
            'password' => 'password',
        ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])
            ->assertUnauthorized()
            ->assertJsonPath('message', 'Invalid credentials.');

        $this->assertGuest('web');
        $this->assertNull($user->refresh()->last_login_at);
    }

    public function test_inactive_user_cannot_login(): void
    {
        $user = User::factory()->inactive()->create([
            'password' => 'password',
        ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])
            ->assertUnauthorized()
            ->assertJsonPath('message', 'Invalid credentials.');

        $this->assertGuest('web');
        $this->assertNull($user->refresh()->last_login_at);
    }

    public function test_successful_login_updates_last_login_at(): void
    {
        $user = User::factory()->active()->create([
            'password' => 'password',
            'last_login_at' => null,
        ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])->assertOk();

        $this->assertNotNull($user->refresh()->last_login_at);
    }

    public function test_failed_login_does_not_update_last_login_at(): void
    {
        $user = User::factory()->active()->create([
            'password' => 'password',
            'last_login_at' => null,
        ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'wrong-password',
        ])->assertUnauthorized();

        $this->assertNull($user->refresh()->last_login_at);
    }

    public function test_inactive_user_cannot_access_profile(): void
    {
        $user = User::factory()->inactive()->create();

        $this->actingAs($user, 'web')
            ->getJson('/api/v1/users/me')
            ->assertUnauthorized();

        $this->assertGuest('web');
    }

    public function test_pending_user_cannot_access_profile(): void
    {
        $user = User::factory()->pending()->create();

        $this->actingAs($user, 'web')
            ->getJson('/api/v1/users/me')
            ->assertUnauthorized();

        $this->assertGuest('web');
    }

    public function test_inactive_admin_cannot_list_users(): void
    {
        $admin = User::factory()
            ->role(Role::Admin)
            ->inactive()
            ->create();

        $this->actingAs($admin, 'web')
            ->getJson('/api/v1/users')
            ->assertUnauthorized();
    }

    public function test_inactive_admin_cannot_access_audit(): void
    {
        $admin = User::factory()
            ->role(Role::Admin)
            ->inactive()
            ->create();

        $this->actingAs($admin, 'web')
            ->getJson('/api/v1/audit/logs')
            ->assertUnauthorized();
    }

    public function test_inactive_admin_cannot_access_sources(): void
    {
        $this->assertDashboardAccessDenied(
            '/api/v1/sources',
            UserStatus::Inactive
        );
    }

    public function test_pending_admin_cannot_access_sources(): void
    {
        $this->assertDashboardAccessDenied(
            '/api/v1/sources',
            UserStatus::Pending
        );
    }

    public function test_inactive_admin_cannot_access_notification_rules(): void
    {
        $this->assertDashboardAccessDenied(
            '/api/v1/notifications/rules',
            UserStatus::Inactive
        );
    }

    public function test_pending_admin_cannot_access_notification_rules(): void
    {
        $this->assertDashboardAccessDenied(
            '/api/v1/notifications/rules',
            UserStatus::Pending
        );
    }

    public function test_inactive_admin_cannot_access_meta_enums(): void
    {
        $this->assertDashboardAccessDenied(
            '/api/v1/meta/enums',
            UserStatus::Inactive
        );
    }

    public function test_pending_admin_cannot_access_meta_enums(): void
    {
        $this->assertDashboardAccessDenied(
            '/api/v1/meta/enums',
            UserStatus::Pending
        );
    }

    private function assertDashboardAccessDenied(
        string $endpoint,
        UserStatus $status
    ): void {
        $factory = User::factory()->role(Role::Admin);

        $user = match ($status) {
            UserStatus::Inactive => $factory->inactive()->create(),
            UserStatus::Pending => $factory->pending()->create(),
            UserStatus::Active => $factory->active()->create(),
        };

        $this->actingAs($user, 'web')
            ->getJson($endpoint)
            ->assertUnauthorized()
            ->assertJsonPath('message', 'Unauthenticated.');

        $this->assertGuest('web');
    }

    public function test_pending_user_does_not_receive_reset_email(): void
    {
        Notification::fake();

        $user = User::factory()->pending()->create();

        $this->postJson('/api/v1/users/forgot-password', [
            'email' => $user->email,
        ])
            ->assertOk()
            ->assertJsonPath(
                'message',
                'If the email exists, a password reset link will be sent.'
            );

        Notification::assertNothingSent();

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_inactive_user_does_not_receive_reset_email(): void
    {
        Notification::fake();

        $user = User::factory()->inactive()->create();

        $this->postJson('/api/v1/users/forgot-password', [
            'email' => $user->email,
        ])
            ->assertOk()
            ->assertJsonPath(
                'message',
                'If the email exists, a password reset link will be sent.'
            );

        Notification::assertNothingSent();

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_active_user_can_receive_reset_email(): void
    {
        Notification::fake();

        $user = User::factory()->active()->create();

        $this->postJson('/api/v1/users/forgot-password', [
            'email' => $user->email,
        ])->assertOk();

        Notification::assertSentTo($user, ResetPassword::class);

        $this->assertDatabaseHas('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_pending_user_cannot_reset_password(): void
    {
        $user = User::factory()->pending()->create();
        $oldPassword = $user->password;
        $token = Password::createToken($user);

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])
            ->assertUnprocessable()
            ->assertJsonPath(
                'message',
                'Invalid or expired password reset token.'
            );

        $this->assertSame($oldPassword, $user->refresh()->password);
    }

    public function test_inactive_user_cannot_use_previous_reset_token(): void
    {
        $user = User::factory()->active()->create([
            'password' => 'password',
        ]);

        $token = Password::createToken($user);

        $user->status = UserStatus::Inactive;
        $user->save();

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])
            ->assertUnprocessable()
            ->assertJsonPath(
                'message',
                'Invalid or expired password reset token.'
            );

        $this->assertTrue(
            Hash::check('password', $user->refresh()->password)
        );
    }

    public function test_login_does_not_expose_administrative_fields(): void
    {
        $user = User::factory()
            ->role(Role::Backend)
            ->active()
            ->create([
                'password' => 'password',
            ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])
            ->assertOk()
            ->assertJsonPath('user.role', 'BACKEND')
            ->assertJsonMissingPath('user.password')
            ->assertJsonMissingPath('user.remember_token')
            ->assertJsonMissingPath('user.created_by')
            ->assertJsonMissingPath('user.has_activated')
            ->assertJsonMissingPath('user.activated_at')
            ->assertJsonMissingPath('user.last_login_at')
            ->assertJsonMissingPath('user.status');
    }

    public function test_profile_does_not_expose_administrative_fields(): void
    {
        $user = User::factory()
            ->role(Role::Backend)
            ->active()
            ->create();

        $this->actingAs($user, 'web')
            ->getJson('/api/v1/users/me')
            ->assertOk()
            ->assertJsonPath('user.role', 'BACKEND')
            ->assertJsonMissingPath('user.password')
            ->assertJsonMissingPath('user.remember_token')
            ->assertJsonMissingPath('user.created_by')
            ->assertJsonMissingPath('user.has_activated')
            ->assertJsonMissingPath('user.activated_at')
            ->assertJsonMissingPath('user.last_login_at')
            ->assertJsonMissingPath('user.status');
    }

    public function test_authenticated_user_loses_access_after_deactivation(): void
    {
        $user = User::factory()->active()->create([
            'password' => 'password',
        ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])->assertOk();

        $this->assertAuthenticatedAs($user, 'web');

        $user->status = UserStatus::Inactive;
        $user->save();

        // Simule une nouvelle requete avec rechargement du compte
        $this->app['auth']->forgetGuards();

        $this->getJson('/api/v1/users/me')
            ->assertUnauthorized();

        $this->assertGuest('web');
    }

    public function test_inactive_user_login_failure_is_audited(): void
    {
        $user = User::factory()->inactive()->create([
            'password' => 'password',
        ]);

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])->assertUnauthorized();

        $record = $this->audit->assertRecorded(
            AuditAction::UserLoginFailed
        );

        $this->assertSame(['email' => $user->email], $record->details);

        $this->audit->assertNotRecorded(
            AuditAction::UserLoginSucceeded
        );
    }

    public function test_inactive_user_password_reset_failure_is_audited(): void
    {
        $user = User::factory()->inactive()->create();
        $token = Password::createToken($user);

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])->assertUnprocessable();

        $record = $this->audit->assertRecorded(
            AuditAction::PasswordResetFailed
        );

        $this->assertSame($user->email, $record->details['email']);

        $this->audit->assertNotRecorded(
            AuditAction::PasswordResetCompleted
        );
    }

    public function test_last_login_is_rolled_back_when_audit_fails(): void
    {
        $user = User::factory()->active()->create([
            'password' => 'password',
            'last_login_at' => null,
        ]);

        $this->audit->failNextWrites();

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])->assertServerError();

        $this->assertGuest('web');
        $this->assertNull($user->refresh()->last_login_at);
        $this->audit->assertNotRecorded(AuditAction::UserLoginSucceeded);
    }
}
