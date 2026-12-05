<?php

namespace App\Modules\Users\Tests\Unit;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Modules\Users\Models\UserInvitation;
use Illuminate\Database\QueryException;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;
use Illuminate\Support\Str;
use Tests\TestCase;

class UserManagementModelsTest extends TestCase
{
    use RefreshDatabase;

    public function test_user_is_active_by_default(): void
    {
        $user = User::factory()->create()->refresh();

        $this->assertSame(UserStatus::Active, $user->status);
        $this->assertTrue($user->isActive());
        $this->assertTrue($user->has_activated);
        $this->assertNotNull($user->activated_at);
        $this->assertNull($user->last_login_at);
        $this->assertNull($user->created_by);
    }

    public function test_pending_user_has_never_been_activated(): void
    {
        $user = User::factory()->pending()->create()->refresh();

        $this->assertTrue($user->isPending());
        $this->assertFalse($user->isActive());
        $this->assertFalse($user->has_activated);
        $this->assertNull($user->activated_at);
        $this->assertNull($user->email_verified_at);
    }

    public function test_inactive_user_can_have_been_activated_before(): void
    {
        $user = User::factory()->inactive()->create()->refresh();

        $this->assertTrue($user->isInactive());
        $this->assertFalse($user->isActive());
        $this->assertTrue($user->has_activated);
        $this->assertNotNull($user->activated_at);
    }

    public function test_cancelled_user_has_never_been_activated(): void
    {
        $user = User::factory()->pending()->inactive()->create()->refresh();

        $this->assertTrue($user->isInactive());
        $this->assertFalse($user->has_activated);
        $this->assertNull($user->activated_at);
    }

    public function test_user_belongs_to_its_creator(): void
    {
        $admin = User::factory()->role(Role::Admin)->create();
        $user = User::factory()->pending()->create();

        $user->created_by = $admin->id;
        $user->save();

        $this->assertTrue($user->creator()->firstOrFail()->is($admin));
    }

    public function test_user_has_an_invitation(): void
    {
        $user = User::factory()->pending()->create();

        $invitation = new UserInvitation;
        $invitation->user_id = $user->id;
        $invitation->token_hash = hash('sha256', Str::random(64));
        $invitation->expires_at = now()->addHours(24);
        $invitation->save();

        $this->assertTrue($invitation->user()->firstOrFail()->is($user));
        $this->assertTrue($user->invitation()->firstOrFail()->is($invitation));
        $this->assertFalse($invitation->isExpired());
        $this->assertArrayNotHasKey('token_hash', $invitation->toArray());
    }

    public function test_expired_invitation_is_detected(): void
    {
        $invitation = new UserInvitation;
        $invitation->expires_at = now()->subMinute();

        $this->assertTrue($invitation->isExpired());
    }

    public function test_invitation_expires_at_its_deadline(): void
    {
        $this->freezeTime();

        $invitation = new UserInvitation;
        $invitation->expires_at = now();

        $this->assertTrue($invitation->isExpired());
    }

    public function test_user_cannot_have_two_invitations(): void
    {
        $user = User::factory()->pending()->create();

        $invitation = new UserInvitation;
        $invitation->user_id = $user->id;
        $invitation->token_hash = hash('sha256', Str::random(64));
        $invitation->expires_at = now()->addHours(24);
        $invitation->save();

        $duplicate = new UserInvitation;
        $duplicate->user_id = $user->id;
        $duplicate->token_hash = hash('sha256', Str::random(64));
        $duplicate->expires_at = now()->addHours(24);

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23505');

        $duplicate->save();
    }

    public function test_invitation_token_hash_must_be_unique(): void
    {
        $firstUser = User::factory()->pending()->create();
        $secondUser = User::factory()->pending()->create();

        $hash = hash('sha256', Str::random(64));

        $invitation = new UserInvitation;
        $invitation->user_id = $firstUser->id;
        $invitation->token_hash = $hash;
        $invitation->expires_at = now()->addHours(24);
        $invitation->save();

        $duplicate = new UserInvitation;
        $duplicate->user_id = $secondUser->id;
        $duplicate->token_hash = $hash;
        $duplicate->expires_at = now()->addHours(24);

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23505');

        $duplicate->save();
    }

    public function test_invitation_requires_an_existing_user(): void
    {
        $invitation = new UserInvitation;
        $invitation->user_id = 0;
        $invitation->token_hash = hash('sha256', Str::random(64));
        $invitation->expires_at = now()->addHours(24);

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23503');

        $invitation->save();
    }

    public function test_creator_must_be_an_existing_user(): void
    {
        $user = User::factory()->create();

        $user->created_by = 0;

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23503');

        $user->save();
    }

    public function test_invalid_user_status_is_rejected(): void
    {
        $user = User::factory()->create();

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23514');

        DB::table('users')->where('id', $user->id)->update([
            'status' => 'INVALID',
        ]);
    }

    public function test_active_user_must_have_been_activated(): void
    {
        $user = User::factory()->pending()->create();

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23514');

        DB::table('users')->where('id', $user->id)->update([
            'status' => 'ACTIVE',
        ]);
    }

    public function test_pending_user_cannot_be_already_activated(): void
    {
        $user = User::factory()->active()->create();

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23514');

        DB::table('users')->where('id', $user->id)->update([
            'status' => 'PENDING',
        ]);
    }

    public function test_never_activated_user_cannot_have_activation_date(): void
    {
        $user = User::factory()->pending()->create();

        $this->expectException(QueryException::class);
        $this->expectExceptionCode('23514');

        DB::table('users')->where('id', $user->id)->update([
            'activated_at' => now(),
        ]);
    }

    public function test_management_migrations_are_reversible(): void
    {
        $user = User::factory()->create();

        $managementMigration = require __DIR__
            .'/../../Database/Migrations/2026_12_05_180000_add_management_fields_to_users_table.php';

        $invitationMigration = require __DIR__
            .'/../../Database/Migrations/2026_12_05_180100_create_user_invitations_table.php';

        // Rollback in reverse migration order.
        $invitationMigration->down();
        $managementMigration->down();

        $this->assertFalse(Schema::hasTable('user_invitations'));

        foreach ([
            'status',
            'has_activated',
            'activated_at',
            'last_login_at',
            'created_by',
        ] as $column) {
            $this->assertFalse(Schema::hasColumn('users', $column));
        }

        $this->assertDatabaseHas('users', [
            'id' => $user->id,
            'email' => $user->email,
        ]);

        // Reapply migrations.
        $managementMigration->up();
        $invitationMigration->up();

        $this->assertTrue(Schema::hasTable('user_invitations'));

        $user->refresh();

        $this->assertTrue($user->isActive());
        $this->assertTrue($user->has_activated);
        $this->assertNull($user->activated_at);
    }
}
