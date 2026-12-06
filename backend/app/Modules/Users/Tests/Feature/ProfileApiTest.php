<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Tests\TestCase;

/**
 * Parametres > Mon compte : chacun modifie son nom et son mot de passe, rien d'autre,
 * et chaque modification est tracee dans le journal d'audit.
 */
class ProfileApiTest extends TestCase
{
    use RefreshDatabase;

    private const PROFILE = '/api/v1/users/me';

    private const PASSWORD = '/api/v1/users/me/password';

    private const CURRENT = 'CurrentPassword2026';

    private const NEW = 'BrandNewPassword2027';

    protected function setUp(): void
    {
        parent::setUp();

        config(['sanctum.stateful' => ['localhost:8080']]);
        $this->withHeader('Origin', 'http://localhost:8080');
    }

    private function member(?Role $role = Role::Devops): User
    {
        return User::factory()->create(['role' => $role, 'name' => 'Nora Ali', 'password' => self::CURRENT]);
    }

    // ------------------------------------------------------------------ profil

    public function test_a_guest_cannot_change_a_profile(): void
    {
        $this->patchJson(self::PROFILE, ['name' => 'X'])->assertUnauthorized();
        $this->putJson(self::PASSWORD, [])->assertUnauthorized();
    }

    public function test_a_user_changes_their_name_and_it_is_recorded(): void
    {
        $user = $this->member();

        $this->actingAs($user, 'web')
            ->patchJson(self::PROFILE, ['name' => '  Nora Benali  '])
            ->assertOk()
            ->assertJsonPath('user.name', 'Nora Benali');

        $this->assertSame('Nora Benali', $user->fresh()?->name);

        $record = $this->audit->assertRecorded(AuditAction::ProfileUpdated);
        $this->assertSame((string) $user->id, $record->actorId);
        $this->assertSame(AuditSubject::User, $record->subjectType);
        $this->assertSame(['before' => ['name' => 'Nora Ali'], 'after' => ['name' => 'Nora Benali']], $record->details);
    }

    public function test_a_user_without_role_can_still_manage_their_account(): void
    {
        $user = $this->member(null);

        $this->actingAs($user, 'web')->patchJson(self::PROFILE, ['name' => 'Nouveau'])->assertOk();
    }

    public function test_a_user_cannot_change_their_email_or_role(): void
    {
        $user = $this->member();

        $this->actingAs($user, 'web')
            ->patchJson(self::PROFILE, ['name' => 'Nora', 'email' => 'other@example.com', 'role' => 'ADMIN'])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['email', 'role']);

        $this->assertSame(Role::Devops, $user->fresh()?->role);
        $this->audit->assertNotRecorded(AuditAction::ProfileUpdated);
    }

    public function test_an_empty_name_is_refused(): void
    {
        $this->actingAs($this->member(), 'web')
            ->patchJson(self::PROFILE, ['name' => '   '])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['name']);
    }

    public function test_the_name_is_not_changed_without_an_audit_record(): void
    {
        $user = $this->member();
        $this->audit->failNextWrites();

        $this->actingAs($user, 'web')->patchJson(self::PROFILE, ['name' => 'Autre'])->assertServerError();

        $this->assertSame('Nora Ali', $user->fresh()?->name);
    }

    // ------------------------------------------------------------------ mot de passe

    public function test_a_user_changes_their_password_and_other_sessions_are_closed(): void
    {
        $user = $this->member();
        $stranger = $this->member(Role::Security);
        $this->storeSession('other-device', $user);
        $this->storeSession('stranger-device', $stranger);

        $this->actingAs($user, 'web')
            ->putJson(self::PASSWORD, $this->passwordChange())
            ->assertOk();

        $this->assertTrue(Hash::check(self::NEW, (string) $user->fresh()?->password));
        $this->assertDatabaseMissing('sessions', ['id' => 'other-device']);
        $this->assertDatabaseHas('sessions', ['id' => 'stranger-device']);

        $record = $this->audit->assertRecorded(AuditAction::PasswordChanged);
        $this->assertSame((string) $user->id, $record->actorId);
        $this->assertNotContains(self::CURRENT, $this->flatten($record));
        $this->assertNotContains(self::NEW, $this->flatten($record));
    }

    public function test_a_wrong_current_password_is_refused_and_recorded(): void
    {
        $user = $this->member();

        $this->actingAs($user, 'web')
            ->putJson(self::PASSWORD, $this->passwordChange(['current_password' => 'NotMyPassword2026']))
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['current_password']);

        $this->assertTrue(Hash::check(self::CURRENT, (string) $user->fresh()?->password));

        $record = $this->audit->assertRecorded(AuditAction::PasswordChangeFailed);
        $this->assertSame(['reason' => 'CURRENT_PASSWORD_INCORRECT'], $record->details);
        $this->assertNotContains('NotMyPassword2026', $this->flatten($record));
        $this->audit->assertNotRecorded(AuditAction::PasswordChanged);
    }

    public function test_a_weak_or_unconfirmed_password_is_refused(): void
    {
        $user = $this->member();

        foreach ([
            ['password' => 'short1', 'password_confirmation' => 'short1'],
            ['password' => 'onlyletterslong', 'password_confirmation' => 'onlyletterslong'],
            ['password' => '123456789012', 'password_confirmation' => '123456789012'],
            ['password' => self::NEW, 'password_confirmation' => 'SomethingElse2027'],
            ['password' => self::CURRENT, 'password_confirmation' => self::CURRENT],
        ] as $attempt) {
            $this->actingAs($user, 'web')
                ->putJson(self::PASSWORD, $this->passwordChange($attempt))
                ->assertUnprocessable()
                ->assertJsonValidationErrors(['password']);
        }

        $this->assertTrue(Hash::check(self::CURRENT, (string) $user->fresh()?->password));
    }

    public function test_the_password_is_not_changed_without_an_audit_record(): void
    {
        $user = $this->member();
        $this->storeSession('other-device', $user);
        $this->audit->failNextWrites();

        $this->actingAs($user, 'web')->putJson(self::PASSWORD, $this->passwordChange())->assertServerError();

        // Meme transaction : rien n'a change, les autres sessions restent ouvertes
        $this->assertTrue(Hash::check(self::CURRENT, (string) $user->fresh()?->password));
        $this->assertDatabaseHas('sessions', ['id' => 'other-device']);
    }

    public function test_password_attempts_are_limited(): void
    {
        $user = $this->member();

        for ($i = 0; $i < 5; $i++) {
            $this->actingAs($user, 'web')
                ->putJson(self::PASSWORD, $this->passwordChange(['current_password' => 'Wrong'.$i.'Password2026']))
                ->assertUnprocessable();
        }

        $this->actingAs($user, 'web')->putJson(self::PASSWORD, $this->passwordChange())->assertTooManyRequests();
    }

    // ------------------------------------------------------------------ outils

    /**
     * @param  array<string, string>  $overrides
     * @return array<string, string>
     */
    private function passwordChange(array $overrides = []): array
    {
        return [
            'current_password' => self::CURRENT,
            'password' => self::NEW,
            'password_confirmation' => self::NEW,
            ...$overrides,
        ];
    }

    private function storeSession(string $id, User $user): void
    {
        DB::table('sessions')->insert([
            'id' => $id,
            'user_id' => $user->id,
            'ip_address' => '10.0.0.1',
            'user_agent' => 'test',
            'payload' => '',
            'last_activity' => time(),
        ]);
    }

    /**
     * Toutes les valeurs d'une ligne d'audit, a plat (pour verifier qu'un secret n'y est pas).
     *
     * @return list<mixed>
     */
    private function flatten(AuditRecord $record): array
    {
        $values = [];
        $details = $record->details;
        array_walk_recursive($details, function (mixed $value) use (&$values): void {
            $values[] = $value;
        });

        return [...$values, $record->actorId, $record->subjectId];
    }
}
