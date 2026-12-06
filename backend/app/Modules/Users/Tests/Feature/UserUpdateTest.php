<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Modules\Users\Models\UserInvitation;
use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Shared\Audit\AuditAction;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Notification;
use Symfony\Component\Mailer\Exception\TransportException;
use Tests\TestCase;

class UserUpdateTest extends TestCase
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

    private function target(): User
    {
        return User::factory()->active()->create([
            'role' => Role::Backend,
        ]);
    }

    private function endpoint(User $user): string
    {
        return "/api/v1/users/{$user->id}";
    }

    /**
     * @return array{user: User, token: string}
     */
    private function pendingInvitation(): array
    {
        $user = User::factory()->pending()->create([
            'role' => Role::Backend,
        ]);

        $token = bin2hex(random_bytes(32));

        $invitation = new UserInvitation;
        $invitation->user_id = $user->id;
        $invitation->token_hash = hash('sha256', $token);
        $invitation->expires_at = now()->addHours(24);
        $invitation->save();

        return [
            'user' => $user,
            'token' => $token,
        ];
    }

    public function test_guest_cannot_update_user(): void
    {
        $user = $this->target();

        $this->patchJson($this->endpoint($user), [
            'name' => 'Updated Name',
        ])->assertUnauthorized();
    }

    public function test_non_admin_cannot_update_user(): void
    {
        $user = $this->target();

        $this->actingAs($this->target(), 'web')
            ->patchJson($this->endpoint($user), [
                'name' => 'Updated Name',
            ])->assertForbidden();
    }

    public function test_admin_can_update_user_name(): void
    {
        $user = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'name' => 'Updated Name',
            ])
            ->assertOk()
            ->assertJsonPath('data.name', 'Updated Name')
            ->assertJsonPath('data.role', 'BACKEND')
            ->assertJsonPath('data.status', 'ACTIVE')
            ->assertJsonPath('invitation_sent', null)
            ->assertJsonMissingPath('data.password')
            ->assertJsonMissingPath('data.token_hash');

        $this->assertSame(
            'Updated Name',
            $user->refresh()->name
        );

        $this->audit->assertRecorded(AuditAction::UserUpdated);

        Notification::assertNothingSent();
    }

    public function test_admin_can_change_user_role(): void
    {
        $user = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'role' => Role::Devops->value,
            ])
            ->assertOk()
            ->assertJsonPath('data.role', 'DEVOPS');

        $this->assertSame(
            Role::Devops,
            $user->refresh()->role
        );

        $this->audit->assertRecorded(
            AuditAction::UserRoleChanged
        );
    }

    public function test_admin_cannot_change_own_role(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin, 'web')
            ->patchJson($this->endpoint($admin), [
                'role' => Role::Backend->value,
            ])->assertForbidden();

        $this->assertSame(
            Role::Admin,
            $admin->refresh()->role
        );

        $this->audit->assertNotRecorded(
            AuditAction::UserRoleChanged
        );
    }

    public function test_admin_can_keep_own_role(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin, 'web')
            ->patchJson($this->endpoint($admin), [
                'name' => 'Updated Admin',
                'role' => Role::Admin->value,
            ])->assertOk();

        $this->assertSame(
            'Updated Admin',
            $admin->refresh()->name
        );

        $this->audit->assertNotRecorded(
            AuditAction::UserRoleChanged
        );
    }

    public function test_role_change_invalidates_sessions(): void
    {
        $user = $this->target();

        $oldRememberToken = $user->getRememberToken();

        DB::table('sessions')->insert([
            'id' => 'test-user-session',
            'user_id' => $user->id,
            'ip_address' => '127.0.0.1',
            'user_agent' => 'Test',
            'payload' => '',
            'last_activity' => now()->timestamp,
        ]);

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'role' => Role::Devops->value,
            ])->assertOk();

        $this->assertDatabaseMissing('sessions', [
            'id' => 'test-user-session',
        ]);

        $this->assertNotSame(
            $oldRememberToken,
            $user->refresh()->getRememberToken()
        );
    }

    public function test_admin_can_update_pending_user_email(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'email' => 'corrected@example.com',
            ])
            ->assertOk()
            ->assertJsonPath('data.email', 'corrected@example.com')
            ->assertJsonPath('data.status', 'PENDING')
            ->assertJsonPath('invitation_sent', true);

        $this->assertSame(
            'corrected@example.com',
            $user->refresh()->email
        );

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

        $this->audit->assertRecorded(AuditAction::UserUpdated);

        $this->audit->assertRecorded(
            AuditAction::UserInvitationResent
        );
    }

    public function test_old_invitation_is_invalid_after_email_change(): void
    {
        $result = $this->pendingInvitation();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($result['user']), [
                'email' => 'corrected@example.com',
            ])->assertOk();

        $this->postJson('/api/v1/users/activate', [
            'token' => $result['token'],
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])->assertUnprocessable();

        $this->assertTrue(
            $result['user']->refresh()->isPending()
        );
    }

    public function test_admin_cannot_change_active_user_email(): void
    {
        $user = $this->target();

        $oldEmail = $user->email;

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'email' => 'changed@example.com',
            ])->assertConflict();

        $this->assertSame(
            $oldEmail,
            $user->refresh()->email
        );

        Notification::assertNothingSent();
    }

    public function test_admin_cannot_change_activated_inactive_user_email(): void
    {
        $user = User::factory()->active()->inactive()->create();

        $oldEmail = $user->email;

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'email' => 'changed@example.com',
            ])->assertConflict();

        $this->assertSame(
            $oldEmail,
            $user->refresh()->email
        );
    }

    public function test_admin_can_change_never_activated_inactive_user_email(): void
    {
        $user = User::factory()->pending()->inactive()->create();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'email' => 'corrected@example.com',
            ])
            ->assertOk()
            ->assertJsonPath('data.email', 'corrected@example.com')
            ->assertJsonPath('data.status', 'INACTIVE')
            ->assertJsonPath('data.has_activated', false)
            ->assertJsonPath('invitation_sent', null);

        $this->assertFalse($user->invitation()->exists());

        Notification::assertNothingSent();
    }

    public function test_duplicate_email_is_rejected(): void
    {
        $result = $this->pendingInvitation();

        $existing = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($result['user']), [
                'email' => $existing->email,
            ])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['email']);
    }

    public function test_user_can_keep_existing_email(): void
    {
        $user = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'name' => 'Updated Name',
                'email' => $user->email,
            ])->assertOk();

        Notification::assertNothingSent();
    }

    public function test_invalid_fields_are_rejected(): void
    {
        $user = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'name' => '',
                'email' => 'invalid-email',
                'role' => 'SUPERADMIN',
            ])
            ->assertUnprocessable()
            ->assertJsonValidationErrors([
                'name',
                'email',
                'role',
            ]);
    }

    public function test_sensitive_fields_cannot_be_updated(): void
    {
        $user = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'status' => 'INACTIVE',
                'password' => 'NewPassword123!',
                'created_by' => 999,
                'has_activated' => false,
                'activated_at' => now()->toISOString(),
            ])
            ->assertUnprocessable()
            ->assertJsonValidationErrors([
                'status',
                'password',
                'created_by',
                'has_activated',
                'activated_at',
            ]);

        $this->assertTrue($user->refresh()->isActive());
    }

    public function test_unchanged_data_does_not_create_business_audit(): void
    {
        $user = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'name' => $user->name,
                'email' => $user->email,
                'role' => Role::Backend->value,
            ])->assertOk();

        $this->audit->assertNotRecorded(
            AuditAction::UserUpdated
        );

        $this->audit->assertNotRecorded(
            AuditAction::UserRoleChanged
        );

        Notification::assertNothingSent();
    }

    public function test_missing_user_returns_not_found(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->patchJson('/api/v1/users/999999', [
                'name' => 'Updated Name',
            ])->assertNotFound();
    }

    public function test_update_is_rolled_back_when_audit_fails(): void
    {
        $user = $this->target();

        $oldName = $user->name;

        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'name' => 'Updated Name',
            ])->assertServerError();

        $this->assertSame(
            $oldName,
            $user->refresh()->name
        );
    }

    public function test_email_change_is_rolled_back_when_audit_fails(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];
        $oldEmail = $user->email;

        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'email' => 'corrected@example.com',
            ])->assertServerError();

        $this->assertSame(
            $oldEmail,
            $user->refresh()->email
        );

        $this->assertDatabaseHas('user_invitations', [
            'user_id' => $user->id,
            'token_hash' => hash('sha256', $result['token']),
        ]);

        Notification::assertNothingSent();
    }

    public function test_role_change_is_rolled_back_when_audit_fails(): void
    {
        $user = $this->target();

        DB::table('sessions')->insert([
            'id' => 'rollback-user-session',
            'user_id' => $user->id,
            'ip_address' => '127.0.0.1',
            'user_agent' => 'Test',
            'payload' => '',
            'last_activity' => now()->timestamp,
        ]);

        $this->audit->failNextWrites();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'role' => Role::Devops->value,
            ])->assertServerError();

        $this->assertSame(
            Role::Backend,
            $user->refresh()->role
        );

        $this->assertDatabaseHas('sessions', [
            'id' => 'rollback-user-session',
        ]);
    }

    public function test_smtp_failure_does_not_rollback_email_change(): void
    {
        $result = $this->pendingInvitation();

        $user = $result['user'];

        Notification::shouldReceive('send')
            ->once()
            ->andThrow(
                new TransportException(
                    'SMTP unavailable'
                )
            );

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'email' => 'corrected@example.com',
            ])
            ->assertOk()
            ->assertJsonPath('invitation_sent', false)
            ->assertJsonPath('data.status', 'PENDING');

        $this->assertSame(
            'corrected@example.com',
            $user->refresh()->email
        );

        $this->assertTrue($user->invitation()->exists());

        $this->audit->assertRecorded(AuditAction::UserUpdated);
    }

    public function test_sensitive_null_fields_are_rejected(): void
    {
        $user = $this->target();

        $this->actingAs($this->admin(), 'web')
            ->patchJson($this->endpoint($user), [
                'status' => null,
                'password' => null,
                'email_verified_at' => null,
            ])
            ->assertUnprocessable()
            ->assertJsonValidationErrors([
                'status',
                'password',
                'email_verified_at',
            ]);
    }

    public function test_out_of_range_user_identifier_is_rejected(): void
    {
        $this->actingAs($this->admin(), 'web')
            ->patchJson('/api/v1/users/999999999999999999999999', [
                'name' => 'Updated Name',
            ])->assertNotFound();
    }
}
