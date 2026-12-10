<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Shared\Audit\AuditAction;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Symfony\Component\Mailer\Exception\TransportException;
use Tests\TestCase;

class UserStatusTest extends TestCase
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

    private function deactivateUrl(User $user): string
    {
        return "/api/v1/users/{$user->id}/deactivate";
    }

    private function reactivateUrl(User $user): string
    {
        return "/api/v1/users/{$user->id}/reactivate";
    }

    private function createSession(User $user): void
    {
        DB::table('sessions')->insert([
            'id' => 'status-test-session-'.$user->id,
            'user_id' => $user->id,
            'ip_address' => '127.0.0.1',
            'user_agent' => 'Test',
            'payload' => base64_encode('test'),
            'last_activity' => now()->timestamp,
        ]);
    }

    public function test_guest_cannot_deactivate_user(): void
    {
        $user = $this->activeUser();

        $this->postJson($this->deactivateUrl($user))
            ->assertUnauthorized();
    }

    public function test_guest_cannot_reactivate_user(): void
    {
        $user = User::factory()->inactive()->create();

        $this->postJson($this->reactivateUrl($user))
            ->assertUnauthorized();
    }

    public function test_non_admin_cannot_deactivate_user(): void
    {
        $actor = $this->activeUser();
        $target = $this->activeUser();

        $this->actingAs($actor)
            ->postJson($this->deactivateUrl($target))
            ->assertForbidden();

        $this->assertTrue($target->fresh()->isActive());
    }

    public function test_non_admin_cannot_reactivate_user(): void
    {
        $actor = $this->activeUser();
        $target = User::factory()->inactive()->create();

        $this->actingAs($actor)
            ->postJson($this->reactivateUrl($target))
            ->assertForbidden();

        $this->assertTrue($target->fresh()->isInactive());
    }

    public function test_admin_can_deactivate_active_user(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user))
            ->assertOk()
            ->assertJsonPath('data.id', $user->id)
            ->assertJsonPath('data.status', 'INACTIVE')
            ->assertJsonPath('data.has_activated', true);

        $this->assertTrue($user->fresh()->isInactive());

        $this->audit->assertRecorded(
            AuditAction::UserDeactivated
        );

        Notification::assertNothingSent();
    }

    public function test_admin_cannot_deactivate_own_account(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($admin))
            ->assertForbidden();

        $this->assertTrue($admin->fresh()->isActive());

        $this->audit->assertNotRecorded(
            AuditAction::UserDeactivated
        );
    }

    public function test_admin_can_deactivate_another_admin(): void
    {
        $admin = $this->admin();
        $target = $this->admin();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($target))
            ->assertOk();

        $this->assertTrue($admin->fresh()->isActive());
        $this->assertTrue($target->fresh()->isInactive());
    }

    public function test_pending_user_cannot_be_deactivated(): void
    {
        $admin = $this->admin();
        $user = User::factory()->pending()->create();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user))
            ->assertStatus(409);

        $this->assertTrue($user->fresh()->isPending());
    }

    public function test_inactive_user_cannot_be_deactivated_again(): void
    {
        $admin = $this->admin();
        $user = User::factory()->inactive()->create();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user))
            ->assertStatus(409);

        $this->audit->assertNotRecorded(
            AuditAction::UserDeactivated
        );
    }

    public function test_deactivation_invalidates_existing_access(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $oldRememberToken = $user->getRememberToken();

        $this->createSession($user);

        Password::broker()->createToken($user);

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user))
            ->assertOk();

        $this->assertDatabaseMissing('sessions', [
            'user_id' => $user->id,
        ]);

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);

        $this->assertNotSame(
            $oldRememberToken,
            $user->fresh()->getRememberToken()
        );
    }

    public function test_deactivation_preserves_account_information(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $original = $user->refresh()->getAttributes();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user))
            ->assertOk();

        $updated = $user->fresh()->getAttributes();

        foreach ([
            'name',
            'email',
            'role',
            'password',
            'has_activated',
            'activated_at',
            'created_at',
            'created_by',
            'last_login_at',
        ] as $field) {
            $this->assertEquals(
                $original[$field],
                $updated[$field]
            );
        }
    }

    public function test_previously_activated_user_can_be_reactivated(): void
    {
        $admin = $this->admin();

        $user = User::factory()->inactive()->create([
            'role' => Role::Backend,
        ]);

        $password = $user->password;
        $activatedAt = $user->activated_at?->toISOString();

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertOk()
            ->assertJsonPath('data.status', 'ACTIVE')
            ->assertJsonPath('data.has_activated', true)
            ->assertJsonPath('invitation_sent', null);

        $user->refresh();

        $this->assertTrue($user->isActive());
        $this->assertSame($password, $user->password);

        $this->assertSame(
            $activatedAt,
            $user->activated_at?->toISOString()
        );

        $this->audit->assertRecorded(
            AuditAction::UserReactivated
        );

        Notification::assertNothingSent();
    }

    public function test_never_activated_user_receives_new_invitation(): void
    {
        $admin = $this->admin();

        $user = User::factory()
            ->pending()
            ->inactive()
            ->create();

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertOk()
            ->assertJsonPath('data.status', 'PENDING')
            ->assertJsonPath('data.has_activated', false)
            ->assertJsonPath('invitation_sent', true);

        $user->refresh();

        $this->assertTrue($user->isPending());

        $this->assertDatabaseHas('user_invitations', [
            'user_id' => $user->id,
        ]);

        Notification::assertSentTo(
            $user,
            UserInvitationNotification::class
        );

        $this->audit->assertRecorded(
            AuditAction::UserReactivated
        );

        $this->audit->assertRecorded(
            AuditAction::UserInvitationResent
        );
    }

    public function test_reactivation_invalidates_previous_access(): void
    {
        $admin = $this->admin();
        $user = User::factory()->inactive()->create();

        $oldRememberToken = $user->getRememberToken();

        $this->createSession($user);

        Password::broker()->createToken($user);

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertOk();

        $this->assertDatabaseMissing('sessions', [
            'user_id' => $user->id,
        ]);

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);

        $this->assertNotSame(
            $oldRememberToken,
            $user->fresh()->getRememberToken()
        );
    }

    public function test_active_user_cannot_be_reactivated(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertStatus(409);

        Notification::assertNothingSent();
    }

    public function test_pending_user_cannot_be_reactivated(): void
    {
        $admin = $this->admin();
        $user = User::factory()->pending()->create();

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertStatus(409);

        Notification::assertNothingSent();
    }

    public function test_missing_user_returns_not_found(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin)
            ->postJson('/api/v1/users/999999/deactivate')
            ->assertNotFound();

        $this->postJson('/api/v1/users/999999/reactivate')
            ->assertNotFound();
    }

    public function test_out_of_range_identifier_is_rejected(): void
    {
        $admin = $this->admin();

        $this->actingAs($admin)
            ->postJson(
                '/api/v1/users/999999999999999999999/deactivate'
            )
            ->assertNotFound();

        $this->postJson(
            '/api/v1/users/999999999999999999999/reactivate'
        )->assertNotFound();
    }

    public function test_request_cannot_override_status_or_role(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user), [
                'status' => 'ACTIVE',
                'role' => 'ADMIN',
                'has_activated' => false,
            ])
            ->assertOk()
            ->assertJsonPath('data.status', 'INACTIVE')
            ->assertJsonPath('data.role', 'BACKEND')
            ->assertJsonPath('data.has_activated', true);
    }

    public function test_deactivation_is_rolled_back_when_audit_fails(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $oldRememberToken = $user->getRememberToken();

        $this->createSession($user);

        Password::broker()->createToken($user);

        $this->audit->failNextWrites();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user))
            ->assertStatus(500);

        $this->assertTrue($user->fresh()->isActive());

        $this->assertSame(
            $oldRememberToken,
            $user->fresh()->getRememberToken()
        );

        $this->assertDatabaseHas('sessions', [
            'user_id' => $user->id,
        ]);

        $this->assertDatabaseHas('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_reactivation_is_rolled_back_when_audit_fails(): void
    {
        $admin = $this->admin();
        $user = User::factory()->inactive()->create();

        $this->audit->failNextWrites();

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertStatus(500);

        $this->assertTrue($user->fresh()->isInactive());

        Notification::assertNothingSent();
    }

    public function test_new_invitation_is_rolled_back_when_audit_fails(): void
    {
        $admin = $this->admin();

        $user = User::factory()
            ->pending()
            ->inactive()
            ->create();

        $this->audit->failNextWrites();

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertStatus(500);

        $this->assertTrue($user->fresh()->isInactive());

        $this->assertDatabaseMissing('user_invitations', [
            'user_id' => $user->id,
        ]);

        Notification::assertNothingSent();
    }

    public function test_smtp_failure_keeps_reactivated_user_pending(): void
    {
        $admin = $this->admin();

        $user = User::factory()
            ->pending()
            ->inactive()
            ->create();

        Notification::shouldReceive('send')
            ->once()
            ->andThrow(
                new TransportException('SMTP unavailable')
            );

        $this->actingAs($admin)
            ->postJson($this->reactivateUrl($user))
            ->assertOk()
            ->assertJsonPath('data.status', 'PENDING')
            ->assertJsonPath('invitation_sent', false);

        $this->assertTrue($user->fresh()->isPending());

        $this->assertDatabaseHas('user_invitations', [
            'user_id' => $user->id,
        ]);

        $this->audit->assertRecorded(
            AuditAction::UserReactivated
        );
    }

    public function test_deactivated_user_cannot_login(): void
    {
        $admin = $this->admin();
        $user = $this->activeUser();

        $this->actingAs($admin)
            ->postJson($this->deactivateUrl($user))
            ->assertOk();

        $this->postJson('/api/v1/users/logout')
            ->assertOk();

        $this->app['auth']->forgetGuards();

        $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'password',
        ])->assertUnauthorized();
    }
}
