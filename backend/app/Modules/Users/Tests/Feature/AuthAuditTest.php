<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Models\User;
use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Tests\TestCase;

/**
 * Journal d'audit des actions d'authentification : chaque action laisse une trace,
 * jamais de mot de passe ni de jeton, et pas d'action si la trace ne peut pas etre ecrite.
 */
class AuthAuditTest extends TestCase
{
    use RefreshDatabase;

    private const PASSWORD = 'TestAuth2026!';

    protected function setUp(): void
    {
        parent::setUp();

        config(['sanctum.stateful' => ['localhost:8080']]);
        $this->withHeader('Origin', 'http://localhost:8080');
    }

    public function test_successful_login_is_recorded(): void
    {
        $user = User::factory()->create(['password' => self::PASSWORD]);

        $this->postJson('/api/v1/users/login', ['email' => $user->email, 'password' => self::PASSWORD])
            ->assertOk();

        $record = $this->audit->assertRecorded(AuditAction::UserLoginSucceeded);
        $this->assertSame(ActorType::User, $record->actorType);
        $this->assertSame((string) $user->id, $record->actorId);
        $this->assertSame(AuditSubject::User, $record->subjectType);
        $this->assertSame((string) $user->id, $record->subjectId);
        $this->assertSame('127.0.0.1', $record->ip);
        $this->assertSame([], $record->details);
    }

    public function test_failed_login_is_recorded_with_the_email_but_never_the_password(): void
    {
        $user = User::factory()->create(['password' => self::PASSWORD]);

        $this->postJson('/api/v1/users/login', ['email' => $user->email, 'password' => 'WrongPassword123!'])
            ->assertUnauthorized();

        $record = $this->audit->assertRecorded(AuditAction::UserLoginFailed);
        $this->assertNull($record->actorId);
        $this->assertSame(['email' => $user->email], $record->details);
        $this->assertNotContains('WrongPassword123!', $this->flatten($record));
        $this->audit->assertNotRecorded(AuditAction::UserLoginSucceeded);
    }

    public function test_invalid_login_request_is_not_recorded(): void
    {
        // Formulaire incomplet : refuse avant toute tentative de connexion
        $this->postJson('/api/v1/users/login', [])->assertUnprocessable();

        $this->audit->assertNothingRecorded();
    }

    public function test_no_login_without_an_audit_record(): void
    {
        $user = User::factory()->create(['password' => self::PASSWORD]);
        $this->audit->failNextWrites();

        $this->postJson('/api/v1/users/login', ['email' => $user->email, 'password' => self::PASSWORD])
            ->assertServerError();

        $this->assertGuest('web');
    }

    public function test_logout_is_recorded(): void
    {
        $user = User::factory()->create();

        $this->actingAs($user, 'web')->postJson('/api/v1/users/logout')->assertOk();

        $this->audit->assertRecorded(
            AuditAction::UserLogout,
            fn (AuditRecord $record): bool => $record->actorId === (string) $user->id
                && $record->subjectId === (string) $user->id,
        );
    }

    public function test_password_reset_request_is_recorded_without_revealing_if_the_email_exists(): void
    {
        Notification::fake();
        $user = User::factory()->create();

        $this->postJson('/api/v1/users/forgot-password', ['email' => $user->email])->assertOk();
        $this->postJson('/api/v1/users/forgot-password', ['email' => 'unknown@example.com'])->assertOk();

        $records = $this->audit->records(AuditAction::PasswordResetRequested);
        $this->assertCount(2, $records);
        $this->assertSame(['email' => $user->email], $records[0]->details);
        $this->assertSame(['email' => 'unknown@example.com'], $records[1]->details);
    }

    public function test_no_reset_email_without_an_audit_record(): void
    {
        Notification::fake();
        $user = User::factory()->create();
        $this->audit->failNextWrites();

        $this->postJson('/api/v1/users/forgot-password', ['email' => $user->email])->assertServerError();

        Notification::assertNothingSent();
    }

    public function test_completed_password_reset_is_recorded_without_the_token_or_password(): void
    {
        $user = User::factory()->create(['password' => 'OldPassword123!']);
        $token = Password::createToken($user);

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])->assertOk();

        $record = $this->audit->assertRecorded(AuditAction::PasswordResetCompleted);
        $this->assertSame((string) $user->id, $record->actorId);
        $this->assertSame((string) $user->id, $record->subjectId);
        $this->assertNotContains($token, $this->flatten($record));
        $this->assertNotContains('NewPassword123!', $this->flatten($record));
    }

    public function test_failed_password_reset_is_recorded(): void
    {
        $user = User::factory()->create();

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => 'invalid-token',
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])->assertUnprocessable();

        $record = $this->audit->assertRecorded(AuditAction::PasswordResetFailed);
        $this->assertSame(['email' => $user->email, 'reason' => Password::INVALID_TOKEN], $record->details);
        $this->assertNotContains('invalid-token', $this->flatten($record));
        $this->audit->assertNotRecorded(AuditAction::PasswordResetCompleted);
    }

    public function test_password_is_not_changed_without_an_audit_record(): void
    {
        $user = User::factory()->create(['password' => 'OldPassword123!']);
        $token = Password::createToken($user);
        $this->audit->failNextWrites();

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])->assertServerError();

        // Meme transaction : le changement de mot de passe est annule, le lien reste utilisable
        $this->assertTrue(Hash::check('OldPassword123!', $user->fresh()->password));
        $this->assertTrue(Password::tokenExists($user, $token));
    }

    /**
     * Toutes les valeurs ecrites dans la ligne d'audit, pour verifier qu'un secret n'y est pas.
     *
     * @return list<mixed>
     */
    private function flatten(AuditRecord $record): array
    {
        $values = [$record->actorId, $record->subjectId, $record->ip];
        $details = $record->details; // copie : array_walk_recursive prend le tableau par reference
        array_walk_recursive($details, function (mixed $value) use (&$values): void {
            $values[] = $value;
        });

        return $values;
    }
}
