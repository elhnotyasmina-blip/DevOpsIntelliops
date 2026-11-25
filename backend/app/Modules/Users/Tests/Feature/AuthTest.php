<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Models\User;
use Illuminate\Auth\Notifications\ResetPassword;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Tests\TestCase;

class AuthTest extends TestCase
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

    public function test_user_can_login_with_valid_credentials(): void
    {
        $user = User::factory()->create([
            'password' => 'TestAuth2026!',
        ]);

        $response = $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'TestAuth2026!',
        ]);

        $response->assertOk()
            ->assertJsonPath('message', 'Login successful.')
            ->assertJsonPath('user.id', $user->id)
            ->assertJsonMissingPath('user.password');

        $this->assertAuthenticatedAs($user, 'web');
    }

    public function test_user_cannot_login_with_invalid_credentials(): void
    {
        $user = User::factory()->create([
            'password' => 'TestAuth2026!',
        ]);

        $response = $this->postJson('/api/v1/users/login', [
            'email' => $user->email,
            'password' => 'WrongPassword123!',
        ]);

        $response->assertUnauthorized();

        $this->assertGuest('web');
    }

    public function test_login_requires_email_and_password(): void
    {
        $this->postJson('/api/v1/users/login', [])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['email', 'password']);
    }

    public function test_authenticated_user_can_access_profile(): void
    {
        $user = User::factory()->create();

        $this->actingAs($user, 'web')
            ->getJson('/api/v1/users/me')
            ->assertOk()
            ->assertJsonPath('user.id', $user->id)
            ->assertJsonMissingPath('user.password');
    }

    public function test_guest_cannot_access_profile(): void
    {
        $this->getJson('/api/v1/users/me')
            ->assertUnauthorized();
    }

    public function test_authenticated_user_can_logout(): void
    {
        $user = User::factory()->create();

        $this->actingAs($user, 'web')
            ->postJson('/api/v1/users/logout')
            ->assertOk()
            ->assertJsonPath('message', 'Logout successful.');

        $this->assertGuest('web');
    }

    public function test_guest_cannot_logout(): void
    {
        $this->postJson('/api/v1/users/logout')
            ->assertUnauthorized();
    }

    public function test_user_can_request_password_reset(): void
    {
        Notification::fake();

        $user = User::factory()->create();

        $this->postJson('/api/v1/users/forgot-password', [
            'email' => $user->email,
        ])
            ->assertOk()
            ->assertJsonPath(
                'message',
                'If the email exists, a password reset link will be sent.'
            );

        Notification::assertSentTo($user, ResetPassword::class);

        $this->assertDatabaseHas('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_forgot_password_does_not_reveal_unknown_email(): void
    {
        Notification::fake();

        $this->postJson('/api/v1/users/forgot-password', [
            'email' => 'unknown@example.com',
        ])
            ->assertOk()
            ->assertJsonPath(
                'message',
                'If the email exists, a password reset link will be sent.'
            );

        Notification::assertNothingSent();
    }

    public function test_forgot_password_requires_valid_email(): void
    {
        $this->postJson('/api/v1/users/forgot-password', [
            'email' => 'invalid-email',
        ])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['email']);
    }

    public function test_user_can_reset_password_with_valid_token(): void
    {
        $user = User::factory()->create([
            'password' => 'OldPassword123!',
        ]);

        $token = Password::createToken($user);

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])
            ->assertOk()
            ->assertJsonPath('message', 'Password reset successful.');

        $this->assertTrue(
            Hash::check('NewPassword123!', $user->fresh()->password)
        );

        $this->assertFalse(
            Hash::check('OldPassword123!', $user->fresh()->password)
        );

        $this->assertDatabaseMissing('password_reset_tokens', [
            'email' => $user->email,
        ]);
    }

    public function test_user_cannot_reset_password_with_invalid_token(): void
    {
        $user = User::factory()->create([
            'password' => 'OldPassword123!',
        ]);

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => 'invalid-token',
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])
            ->assertUnprocessable()
            ->assertJsonPath(
                'message',
                'Invalid or expired password reset token.'
            );

        $this->assertTrue(
            Hash::check('OldPassword123!', $user->fresh()->password)
        );
    }

    public function test_password_reset_token_cannot_be_reused(): void
    {
        $user = User::factory()->create();

        $token = Password::createToken($user);

        $payload = [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ];

        $this->postJson('/api/v1/users/reset-password', $payload)
            ->assertOk();

        $this->postJson('/api/v1/users/reset-password', $payload)
            ->assertUnprocessable();
    }

    public function test_reset_password_rejects_weak_password(): void
    {
        $user = User::factory()->create();

        $token = Password::createToken($user);

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => '123',
            'password_confirmation' => '123',
        ])
            ->assertUnprocessable()
            ->assertJsonValidationErrors(['password']);
    }

    public function test_expired_password_reset_token_is_rejected(): void
    {
        $user = User::factory()->create();

        $token = Password::createToken($user);

        $this->travel(61)->minutes();

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])->assertUnprocessable();

        $this->travelBack();
    }

    public function test_login_is_rate_limited(): void
    {
        $user = User::factory()->create([
            'password' => 'OldPassword123!',
        ]);

        $payload = [
            'email' => $user->email,
            'password' => 'WrongPassword123!',
        ];

        for ($i = 0; $i < 5; $i++) {
            $this->postJson('/api/v1/users/login', $payload)
                ->assertUnauthorized();
        }

        $this->postJson('/api/v1/users/login', $payload)
            ->assertStatus(429);
    }

    public function test_login_requires_stateful_session(): void
    {
        $user = User::factory()->create([
            'password' => 'OldPassword123!',
        ]);

        $this->withHeader('Origin', 'http://untrusted.example.com')
            ->postJson('/api/v1/users/login', [
                'email' => $user->email,
                'password' => 'OldPassword123!',
            ])
            ->assertForbidden();
    }

    public function test_password_reset_removes_existing_sessions(): void
    {
        $user = User::factory()->create();
        $otherUser = User::factory()->create();

        DB::table('sessions')->insert([
            [
                'id' => 'old-user-session',
                'user_id' => $user->id,
                'payload' => '',
                'last_activity' => time(),
            ],
            [
                'id' => 'other-user-session',
                'user_id' => $otherUser->id,
                'payload' => '',
                'last_activity' => time(),
            ],
        ]);

        $token = Password::createToken($user);

        $this->postJson('/api/v1/users/reset-password', [
            'email' => $user->email,
            'token' => $token,
            'password' => 'NewPassword123!',
            'password_confirmation' => 'NewPassword123!',
        ])->assertOk();

        $this->assertDatabaseMissing('sessions', [
            'id' => 'old-user-session',
        ]);

        $this->assertDatabaseHas('sessions', [
            'id' => 'other-user-session',
        ]);
    }

    public function test_password_reset_logs_out_authenticated_user(): void
    {
        $user = User::factory()->create();

        $token = Password::createToken($user);

        $this->actingAs($user, 'web')
            ->postJson('/api/v1/users/reset-password', [
                'email' => $user->email,
                'token' => $token,
                'password' => 'NewPassword123!',
                'password_confirmation' => 'NewPassword123!',
            ])
            ->assertOk();

        $this->assertGuest('web');
    }
}
