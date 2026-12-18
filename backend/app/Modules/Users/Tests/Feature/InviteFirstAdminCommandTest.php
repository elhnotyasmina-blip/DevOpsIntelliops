<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Modules\Users\Models\UserInvitation;
use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditSubject;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Notification;
use Symfony\Component\Mailer\Exception\TransportException;
use Tests\TestCase;

/**
 * Commande users:invite-admin : premier administrateur invite depuis le serveur, par le
 * circuit normal (lien d'activation), seulement tant qu'aucun administrateur n'est actif.
 */
class InviteFirstAdminCommandTest extends TestCase
{
    use RefreshDatabase;

    private const EMAIL = 'premier.admin@example.com';

    protected function setUp(): void
    {
        parent::setUp();

        Notification::fake();
    }

    public function test_first_admin_is_invited_pending_with_an_invitation_and_a_system_audit_line(): void
    {
        $this->artisan('users:invite-admin', ['email' => self::EMAIL, 'name' => 'Premier Admin'])
            ->expectsOutputToContain('Invitation envoyee a '.self::EMAIL)
            ->assertSuccessful();

        $user = User::query()->where('email', self::EMAIL)->firstOrFail();
        $this->assertSame(Role::Admin, $user->role);
        $this->assertSame(UserStatus::Pending, $user->status);
        $this->assertFalse($user->has_activated);
        $this->assertNull($user->created_by);
        $this->assertSame(1, UserInvitation::query()->where('user_id', $user->id)->count());

        Notification::assertSentTo($user, UserInvitationNotification::class);

        $record = $this->audit->assertRecorded(AuditAction::UserCreated);
        $this->assertSame(ActorType::System, $record->actorType);
        $this->assertNull($record->actorId);
        $this->assertSame(AuditSubject::User, $record->subjectType);
        $this->assertSame((string) $user->id, $record->subjectId);
        $this->assertSame('CONSOLE', $record->details['origin']);
        $this->assertSame('ADMIN', $record->details['role']);
    }

    public function test_it_is_refused_when_an_active_admin_exists(): void
    {
        User::factory()->active()->role(Role::Admin)->create();

        $this->artisan('users:invite-admin', ['email' => self::EMAIL, 'name' => 'Intrus'])
            ->expectsOutputToContain('Un administrateur actif existe deja')
            ->assertFailed();

        $this->assertFalse(User::query()->where('email', self::EMAIL)->exists());
        Notification::assertNothingSent();
        $this->audit->assertNothingRecorded();
    }

    public function test_it_works_again_when_every_admin_is_inactive(): void
    {
        User::factory()->inactive()->role(Role::Admin)->create();
        User::factory()->active()->role(Role::Security)->create();

        $this->artisan('users:invite-admin', ['email' => self::EMAIL, 'name' => 'Secours'])
            ->assertSuccessful();

        $this->assertTrue(User::query()->where('email', self::EMAIL)->exists());
    }

    public function test_running_it_again_renews_the_link_of_the_pending_admin(): void
    {
        $this->artisan('users:invite-admin', ['email' => self::EMAIL, 'name' => 'Premier Admin'])
            ->assertSuccessful();
        $user = User::query()->where('email', self::EMAIL)->firstOrFail();
        $firstHash = UserInvitation::query()->where('user_id', $user->id)->value('token_hash');

        $this->artisan('users:invite-admin', ['email' => self::EMAIL, 'name' => 'Premier Admin'])
            ->expectsOutputToContain('Nouvelle invitation envoyee')
            ->assertSuccessful();

        $this->assertSame(1, User::query()->where('email', self::EMAIL)->count());
        $invitations = UserInvitation::query()->where('user_id', $user->id)->pluck('token_hash');
        $this->assertCount(1, $invitations);
        $this->assertNotSame($firstHash, $invitations->first());

        $record = $this->audit->assertRecorded(AuditAction::UserInvitationResent);
        $this->assertSame(ActorType::System, $record->actorType);
    }

    public function test_the_email_of_another_account_is_refused(): void
    {
        User::factory()->pending()->role(Role::Backend)->create(['email' => self::EMAIL]);

        $this->artisan('users:invite-admin', ['email' => self::EMAIL, 'name' => 'Premier Admin'])
            ->expectsOutputToContain('Cet email appartient deja a un compte')
            ->assertFailed();

        $this->assertSame(Role::Backend, User::query()->where('email', self::EMAIL)->firstOrFail()->role);
        Notification::assertNothingSent();
    }

    public function test_an_invalid_email_is_refused(): void
    {
        $this->artisan('users:invite-admin', ['email' => 'pas-un-email', 'name' => 'Premier Admin'])
            ->assertFailed();

        $this->assertSame(0, User::query()->count());
        $this->audit->assertNothingRecorded();
    }

    public function test_a_mail_failure_is_reported_without_ever_showing_the_link(): void
    {
        Notification::shouldReceive('send')->once()->andThrow(new TransportException('SMTP indisponible'));

        $this->artisan('users:invite-admin', ['email' => self::EMAIL, 'name' => 'Premier Admin'])
            ->expectsOutputToContain("l'email n'est pas parti")
            ->doesntExpectOutputToContain('token')
            ->doesntExpectOutputToContain('activate-account')
            ->assertFailed();

        // Compte en attente : relancer la commande enverra un nouveau lien
        $this->assertSame(UserStatus::Pending, User::query()->where('email', self::EMAIL)->firstOrFail()->status);
    }
}
