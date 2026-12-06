<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Modules\Users\Models\UserInvitation;
use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Shared\Audit\AuditAction;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Notification;
use Symfony\Component\Mailer\Exception\TransportException;
use Tests\TestCase;

class UserInvitationTest extends TestCase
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

    /**
     * @return array<string, string>
     */
    private function invitationData(): array
    {
        return [
            'name' => 'New User',
            'email' => 'invited@example.com',
            'role' => Role::Backend->value,
        ];
    }

    /**
     * @return array{user: User, token: string}
     */
    private function pendingInvitation(bool $expired = false): array
    {
        $user = User::factory()->pending()->create([
            'role' => Role::Backend,
        ]);

        $token = bin2hex(random_bytes(32));

        $invitation = new UserInvitation;
        $invitation->user_id = $user->id;
        $invitation->token_hash = hash('sha256', $token);
        $invitation->expires_at = $expired
            ? now()->subMinute()
            : now()->addHours(24);

        $invitation->save();

        return [
            'user' => $user,
            'token' => $token,
        ];
    }

    /**
     * @return array<string, string>
     */
    private function activationData(string $token): array
    {
        return [
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ];
    }

    public function test_guest_cannot_invite_user(): void
    {
        $this->postJson('/api/v1/users', $this->invitationData())
            ->assertUnauthorized();
    }

    public function test_non_admin_cannot_invite_user(): void
    {
        $user = User::factory()->active()->create([
            'role' => Role::Backend,
        ]);

        $this->actingAs($user, 'web')
            ->postJson('/api/v1/users', $this->invitationData())
            ->assertForbidden();
    }

    public function test_admin_can_invite_user(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin, 'web')
            ->postJson('/api/v1/users', $this->invitationData())
            ->assertCreated()
            ->assertJsonPath('data.name', 'New User')
            ->assertJsonPath('data.email', 'invited@example.com')
            ->assertJsonPath('data.role', 'BACKEND')
            ->assertJsonPath('data.status', 'PENDING')
            ->assertJsonPath('data.has_activated', false)
            ->assertJsonPath('data.activated_at', null)
            ->assertJsonPath('data.created_by.id', $admin->id)
            ->assertJsonPath('invitation_sent', true)
            ->assertJsonMissingPath('data.password')
            ->assertJsonMissingPath('data.token_hash')
            ->assertJsonMissingPath('token');

        $user = User::query()
            ->where('email', 'invited@example.com')
            ->firstOrFail();

        $this->assertTrue($user->isPending());
        $this->assertFalse($user->has_activated);
        $this->assertNull($user->email_verified_at);
        $this->assertSame($admin->id, $user->created_by);

        $invitation = $user->invitation()->firstOrFail();

        $this->assertSame(64, strlen($invitation->token_hash));
        $this->assertFalse($invitation->isExpired());

        Notification::assertSentTo(
            $user,
            UserInvitationNotification::class
        );

        $this->audit->assertRecorded(AuditAction::UserCreated);
    }

    public function test_invitation_requires_valid_fields(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->postJson('/api/v1/users', [])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['name', 'email', 'role']);
    }

    public function test_duplicate_email_is_rejected(): void
    {
        User::factory()->create([
            'email' => 'invited@example.com',
        ]);

        $this->actingAs($this->admin(), 'web')
            ->postJson('/api/v1/users', $this->invitationData())
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['email']);

        Notification::assertNothingSent();
    }

    public function test_invalid_role_is_rejected(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->postJson('/api/v1/users', [
                ...$this->invitationData(),
                'role' => 'SUPERADMIN',
            ])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['role']);
    }

    public function test_invitation_is_rolled_back_when_audit_fails(): void
    {
        $admin = $this->admin();

        $this->audit->failNextWrites();

        $this->actingAs($admin, 'web')
            ->postJson('/api/v1/users', $this->invitationData())
            ->assertServerError();

        $this->assertDatabaseMissing('users', [
            'email' => 'invited@example.com',
        ]);

        $this->assertDatabaseCount('user_invitations', 0);

        Notification::assertNothingSent();
    }

    public function test_pending_user_can_activate_account(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];

        $this->postJson(
            '/api/v1/users/activate',
            $this->activationData($result['token'])
        )->assertOk();

        $user->refresh();

        $this->assertTrue($user->isActive());
        $this->assertTrue($user->has_activated);
        $this->assertNotNull($user->activated_at);
        $this->assertNotNull($user->email_verified_at);

        $this->assertTrue(
            Hash::check('NewPassword123!', $user->password)
        );

        $this->assertDatabaseMissing('user_invitations', [
            'user_id' => $user->id,
        ]);

        $this->assertGuest('web');

        $this->audit->assertRecorded(AuditAction::UserActivated);
    }

    public function test_activation_token_cannot_be_reused(): void
    {
        $result = $this->pendingInvitation();

        $data = $this->activationData($result['token']);

        $this->postJson('/api/v1/users/activate', $data)
            ->assertOk();

        $this->postJson('/api/v1/users/activate', $data)
            ->assertUnprocessable();
    }

    public function test_expired_invitation_is_rejected(): void
    {
        $result = $this->pendingInvitation(expired: true);

        $this->postJson(
            '/api/v1/users/activate',
            $this->activationData($result['token'])
        )->assertUnprocessable();

        $this->assertTrue($result['user']->refresh()->isPending());
        $this->audit->assertNotRecorded(AuditAction::UserActivated);
    }

    public function test_invalid_invitation_token_is_rejected(): void
    {
        $this->postJson(
            '/api/v1/users/activate',
            $this->activationData(bin2hex(random_bytes(32)))
        )->assertUnprocessable()
            ->assertJsonPath(
                'message',
                'Invalid or expired invitation token.'
            );
    }

    public function test_weak_activation_password_is_rejected(): void
    {
        $result = $this->pendingInvitation();

        $this->postJson('/api/v1/users/activate', [
            'token' => $result['token'],
            'password' => 'weak',
            'password_confirmation' => 'weak',
        ])->assertUnprocessable()
            ->assertJsonValidationErrors(['password']);

        $this->assertTrue($result['user']->refresh()->isPending());
    }

    public function test_activation_requires_at_least_twelve_characters(): void
    {
        $this->assertActivationPasswordRejected('Abcdef12345');
    }

    public function test_activation_password_requires_letters(): void
    {
        $this->assertActivationPasswordRejected('123456789012');
    }

    public function test_activation_password_requires_numbers(): void
    {
        $this->assertActivationPasswordRejected('abcdefghijkl');
    }

    public function test_activation_accepts_shared_password_policy(): void
    {
        $result = $this->pendingInvitation();
        $password = 'intelliops12';

        $this->postJson('/api/v1/users/activate', [
            'token' => $result['token'],
            'password' => $password,
            'password_confirmation' => $password,
        ])->assertOk();

        $user = $result['user']->refresh();

        $this->assertTrue($user->isActive());
        $this->assertTrue($user->has_activated);
        $this->assertTrue(Hash::check($password, $user->password));

        $this->assertDatabaseMissing('user_invitations', [
            'user_id' => $user->id,
        ]);

        $this->audit->assertRecorded(AuditAction::UserActivated);
    }

    private function assertActivationPasswordRejected(string $password): void
    {
        $result = $this->pendingInvitation();
        $user = $result['user'];
        $oldPassword = $user->password;

        $this->postJson('/api/v1/users/activate', [
            'token' => $result['token'],
            'password' => $password,
            'password_confirmation' => $password,
        ])->assertUnprocessable()
            ->assertJsonValidationErrors(['password']);

        $user->refresh();

        $this->assertTrue($user->isPending());
        $this->assertFalse($user->has_activated);
        $this->assertSame($oldPassword, $user->password);

        $this->assertDatabaseHas('user_invitations', [
            'user_id' => $user->id,
            'token_hash' => hash('sha256', $result['token']),
        ]);

        $this->audit->assertNotRecorded(AuditAction::UserActivated);
    }

    public function test_inactive_user_cannot_activate_account(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];
        $user->status = UserStatus::Inactive;
        $user->save();

        $this->postJson(
            '/api/v1/users/activate',
            $this->activationData($result['token'])
        )->assertUnprocessable();

        $this->assertTrue($user->refresh()->isInactive());
    }

    public function test_activation_is_rolled_back_when_audit_fails(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];
        $oldPassword = $user->password;

        $this->audit->failNextWrites();

        $this->postJson(
            '/api/v1/users/activate',
            $this->activationData($result['token'])
        )->assertServerError();

        $user->refresh();

        $this->assertTrue($user->isPending());
        $this->assertFalse($user->has_activated);
        $this->assertSame($oldPassword, $user->password);

        $this->assertDatabaseHas('user_invitations', [
            'user_id' => $user->id,
            'token_hash' => hash('sha256', $result['token']),
        ]);
    }

    public function test_admin_can_resend_invitation(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/resend-invitation")
            ->assertOk()
            ->assertJsonPath('data.status', 'PENDING')
            ->assertJsonPath('invitation_sent', true);

        $invitation = $user->invitation()->firstOrFail();

        $this->assertNotSame(
            hash('sha256', $result['token']),
            $invitation->token_hash
        );

        $this->assertFalse($invitation->isExpired());

        Notification::assertSentTo(
            $user,
            UserInvitationNotification::class
        );

        $this->audit->assertRecorded(
            AuditAction::UserInvitationResent
        );
    }

    public function test_old_token_is_invalid_after_resend(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/resend-invitation")
            ->assertOk();

        $this->postJson(
            '/api/v1/users/activate',
            $this->activationData($result['token'])
        )->assertUnprocessable();
    }

    public function test_admin_can_resend_expired_invitation(): void
    {
        $result = $this->pendingInvitation(expired: true);

        $user = $result['user'];

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/resend-invitation")
            ->assertOk();

        $this->assertFalse(
            $user->invitation()->firstOrFail()->isExpired()
        );
    }

    public function test_admin_can_cancel_invitation(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/cancel-invitation")
            ->assertOk()
            ->assertJsonPath('data.status', 'INACTIVE')
            ->assertJsonPath('data.has_activated', false);

        $this->assertTrue($user->refresh()->isInactive());

        $this->assertDatabaseMissing('user_invitations', [
            'user_id' => $user->id,
        ]);

        $this->audit->assertRecorded(
            AuditAction::UserInvitationCancelled
        );
    }

    public function test_cancelled_invitation_token_is_invalid(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/cancel-invitation")
            ->assertOk();

        $this->postJson(
            '/api/v1/users/activate',
            $this->activationData($result['token'])
        )->assertUnprocessable();
    }

    public function test_active_user_invitation_cannot_be_managed(): void
    {
        $user = User::factory()->active()->create();

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/resend-invitation")
            ->assertConflict();

        $this->postJson("/api/v1/users/{$user->id}/cancel-invitation")
            ->assertConflict();

        $this->assertTrue($user->refresh()->isActive());
    }

    public function test_non_admin_cannot_manage_invitations(): void
    {
        $result = $this->pendingInvitation();

        $target = $result['user'];

        $user = User::factory()->active()->create([
            'role' => Role::Backend,
        ]);

        $this->actingAs($user, 'web')
            ->postJson("/api/v1/users/{$target->id}/resend-invitation")
            ->assertForbidden();

        $this->postJson("/api/v1/users/{$target->id}/cancel-invitation")
            ->assertForbidden();
    }

    public function test_missing_user_returns_not_found(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->postJson('/api/v1/users/999999/resend-invitation')
            ->assertNotFound();

        $this->postJson('/api/v1/users/999999/cancel-invitation')
            ->assertNotFound();
    }

    public function test_smtp_failure_keeps_user_pending(): void
    {
        Notification::shouldReceive('send')
            ->once()
            ->andThrow(
                new TransportException(
                    'SMTP unavailable'
                )
            );

        $this->actingAs($this->admin(), 'web')
            ->postJson('/api/v1/users', $this->invitationData())
            ->assertCreated()
            ->assertJsonPath('invitation_sent', false)
            ->assertJsonPath('data.status', 'PENDING');

        $user = User::query()
            ->where('email', 'invited@example.com')
            ->firstOrFail();

        $this->assertTrue($user->isPending());
        $this->assertTrue($user->invitation()->exists());

        $this->audit->assertRecorded(AuditAction::UserCreated);
    }

    public function test_email_contains_valid_activation_token(): void
    {
        config([
            'app.frontend_url' => 'http://localhost:8080',
            'app.frontend_activation_path' => '/activate-account',
        ]);

        $this->actingAs($this->admin(), 'web')
            ->postJson('/api/v1/users', $this->invitationData())
            ->assertCreated();

        $user = User::query()
            ->where('email', 'invited@example.com')
            ->firstOrFail();

        $invitation = $user->invitation()->firstOrFail();

        Notification::assertSentTo(
            $user,
            UserInvitationNotification::class,
            function (UserInvitationNotification $notification) use ($user, $invitation): bool {
                $mail = $notification->toMail($user);

                $url = (string) $mail->actionUrl;

                $this->assertStringStartsWith(
                    'http://localhost:8080/activate-account?',
                    $url
                );

                parse_str((string) parse_url($url, PHP_URL_QUERY), $query);

                $token = $query['token'] ?? null;

                $this->assertIsString($token);
                $this->assertMatchesRegularExpression('/^[a-f0-9]{64}$/', $token);

                $this->assertSame(
                    $invitation->token_hash,
                    hash('sha256', $token)
                );

                return true;
            }
        );
    }

    public function test_resend_is_rolled_back_when_audit_fails(): void
    {
        $result = $this->pendingInvitation();
        $user = $result['user'];

        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/resend-invitation")
            ->assertServerError();

        $this->assertTrue($user->refresh()->isPending());

        $this->assertDatabaseHas('user_invitations', [
            'user_id' => $user->id,
            'token_hash' => hash('sha256', $result['token']),
        ]);

        Notification::assertNothingSent();

        $this->audit->assertNotRecorded(
            AuditAction::UserInvitationResent
        );
    }

    public function test_cancel_is_rolled_back_when_audit_fails(): void
    {
        $result = $this->pendingInvitation();
        $user = $result['user'];

        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')
            ->postJson("/api/v1/users/{$user->id}/cancel-invitation")
            ->assertServerError();

        $this->assertTrue($user->refresh()->isPending());

        $this->assertDatabaseHas('user_invitations', [
            'user_id' => $user->id,
            'token_hash' => hash('sha256', $result['token']),
        ]);

        $this->audit->assertNotRecorded(
            AuditAction::UserInvitationCancelled
        );
    }
}
