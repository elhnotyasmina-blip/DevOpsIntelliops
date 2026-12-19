<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use Illuminate\Auth\Notifications\ResetPassword;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Symfony\Component\Mailer\Exception\TransportException;
use Tests\TestCase;

class UserPasswordResetTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();

        Notification::fake();

        config(['sanctum.stateful' => ['localhost:8080']]);

        $this->withHeader('Origin', 'http://localhost:8080');
    }

    private function admin(): User
    {
        return User::factory()->active()->create([
            'role' => Role::Admin,
        ]);
    }

    private function activeUser(): User
    {
        return User::factory()->active()->create([
            'role' => Role::Backend,
        ]);
    }

    private function resetUrl(User $user): string
    {
        return "/api/v1/users/{$user->id}/send-password-reset";
    }

    public function test_guest_cannot_request_admin_password_reset(): void
    {
        $user = $this->activeUser();

        $this->postJson($this->resetUrl($user))
            ->assertUnauthorized();

        Notification::assertNothingSent();
    }

    public function test_non_admin_cannot_request_password_reset(): void
    {
        $actor = $this->activeUser();
        $target = $this->activeUser();

        $this->actingAs($actor)
            ->postJson($this->resetUrl($target))
            ->assertForbidden();

        Notification::assertNothingSent();
    }

    public function test_inactive_admin_cannot_request_password_reset(): void
    {
        $admin = User::factory()->inactive()->create([
            'role' => Role::Admin,
        ]);

        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertUnauthorized();

        Notification::assertNothingSent();
    }

    public function test_admin_can_send_password_reset_link(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertOk()
            ->assertJsonPath('reset_link_sent', true)
            ->assertJsonMissingPath('token')
            ->assertJsonMissingPath('password');

        Notification::assertSentTo(
            $user,
            ResetPassword::class
        );

        $this->assertDatabaseHas('password_reset_tokens', [
            'email' => $user->email,
        ]);

        $this->audit->assertRecorded(
            AuditAction::UserPasswordResetRequested
        );
    }

    public function test_password_reset_request_preserves_current_password(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $password = $user->password;
        $rememberToken = $user->getRememberToken();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertOk();

        $user->refresh();

        $this->assertSame($password, $user->password);

        $this->assertSame(
            $rememberToken,
            $user->getRememberToken()
        );

        $this->assertTrue($user->isActive());
    }

    public function test_pending_user_cannot_receive_password_reset(): void
    {
        $admin = $this->admin();
        $user = User::factory()->pending()->create();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertStatus(409);

        Notification::assertNothingSent();

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_inactive_user_cannot_receive_password_reset(): void
    {
        $admin = $this->admin();
        $user = User::factory()->inactive()->create();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertStatus(409);

        Notification::assertNothingSent();

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_missing_user_returns_not_found(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin)
            ->postJson('/api/v1/users/999999/send-password-reset')
            ->assertNotFound();

        Notification::assertNothingSent();
    }

    public function test_out_of_range_identifier_is_rejected(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin)
            ->postJson(
                '/api/v1/users/999999999999999999999/send-password-reset'
            )
            ->assertNotFound();

        Notification::assertNothingSent();
    }

    public function test_repeated_password_reset_request_is_throttled(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertOk();

        $this->postJson($this->resetUrl($user))
            ->assertStatus(429);

        Notification::assertSentToTimes(
            $user,
            ResetPassword::class,
            1
        );
    }

    public function test_existing_public_reset_token_prevents_immediate_admin_reset(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $token = Password::broker()->createToken($user);

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertStatus(429);

        $this->assertTrue(
            Password::broker()->tokenExists($user, $token)
        );

        Notification::assertNothingSent();
    }

    public function test_new_reset_token_invalidates_previous_token(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $oldToken = Password::broker()->createToken($user);

        $this->travel(61)->seconds();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertOk();

        $this->assertFalse(
            Password::broker()->tokenExists($user, $oldToken)
        );

        Notification::assertSentTo(
            $user,
            ResetPassword::class,
            function (ResetPassword $notification) use ($user): bool {
                return Password::broker()->tokenExists(
                    $user,
                    $notification->token
                );
            }
        );
    }

    public function test_admin_generated_token_can_reset_password_only_once(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertOk();

        $notifications = Notification::sent(
            $user,
            ResetPassword::class
        );

        $this->assertCount(1, $notifications);

        $notification = $notifications->first();

        $this->assertInstanceOf(
            ResetPassword::class,
            $notification
        );

        $token = $notification->token;

        $this->postJson('/api/v1/users/logout')
            ->assertOk();

        $this->app['auth']->forgetGuards();

        $data = [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ];

        $this->postJson('/api/v1/users/reset-password', $data)
            ->assertOk();

        $this->assertTrue(
            Hash::check('NewPassword123!', $user->fresh()->password)
        );

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);

        $this->postJson('/api/v1/users/reset-password', $data)
            ->assertUnprocessable();

        $this->audit->assertRecorded(
            AuditAction::PasswordResetCompleted
        );
    }

    public function test_reset_token_is_rolled_back_when_audit_fails(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->audit->failNextWrites();

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertStatus(500);

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);

        Notification::assertNothingSent();
    }

    public function test_smtp_failure_returns_service_unavailable(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        Notification::shouldReceive('send')
            ->once()
            ->andThrow(
                new TransportException('SMTP unavailable')
            );

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user))
            ->assertStatus(503)
            ->assertJsonPath('reset_link_sent', false)
            ->assertJsonMissingPath('token');

        $this->assertDatabaseHas('password_reset_tokens', [
            'email' => $user->email,
        ]);

        $this->audit->assertRecorded(
            AuditAction::UserPasswordResetRequested
        );
    }

    public function test_request_body_cannot_override_target_or_password(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();
        $other = $this->activeUser();

        $password = $user->password;

        $this->actingAs($admin)
            ->postJson($this->resetUrl($user), [
                'email' => $other->email,
                'password' => 'InjectedPassword123!',
                'role' => 'ADMIN',
                'status' => 'INACTIVE',
            ])
            ->assertOk();

        Notification::assertSentTo(
            $user,
            ResetPassword::class
        );

        Notification::assertNotSentTo(
            $other,
            ResetPassword::class
        );

        $user->refresh();

        $this->assertSame($password, $user->password);
        $this->assertSame(Role::Backend, $user->role);
        $this->assertTrue($user->isActive());
    }
}
