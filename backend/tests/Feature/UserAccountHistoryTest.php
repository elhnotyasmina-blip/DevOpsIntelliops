<?php

namespace Tests\Feature;

use App\Modules\Audit\Contracts\UserAccountHistory;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\DatabaseAuditTrail;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class UserAccountHistoryTest extends TestCase
{
    use RefreshDatabase;

    private User $admin;

    private User $target;

    private User $other;

    protected function setUp(): void
    {
        parent::setUp();

        $this->admin = User::factory()->create([
            'role' => Role::Admin,
        ]);

        $this->target = User::factory()->create([
            'role' => Role::Backend,
        ]);

        $this->other = User::factory()->create([
            'role' => Role::Frontend,
        ]);
    }

    private function history(): UserAccountHistory
    {
        return app(UserAccountHistory::class);
    }

    private function record(
        User $actor,
        AuditAction $action,
        ?User $subject = null,
    ): void {
        app(DatabaseAuditTrail::class)->record(
            AuditRecord::user(
                $actor->id,
                $action,
                Request::create('/test', 'POST'),
                $subject === null ? null : AuditSubject::User,
                $subject?->id,
            )
        );
    }

    public function test_empty_history_returns_empty_page(): void
    {
        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([], $result['data']);
        $this->assertNull($result['next_cursor']);
        $this->assertNull($result['prev_cursor']);
    }

    public function test_user_login_and_logout_are_included(): void
    {
        $this->record(
            $this->target,
            AuditAction::UserLoginSucceeded,
        );

        $this->record(
            $this->target,
            AuditAction::UserLogout,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([
            AuditAction::UserLogout->value,
            AuditAction::UserLoginSucceeded->value,
        ], array_column($result['data'], 'action'));
    }

    public function test_administrative_actions_appear_in_target_history(): void
    {
        $this->record(
            $this->admin,
            AuditAction::UserCreated,
            $this->target,
        );

        $this->record(
            $this->admin,
            AuditAction::UserRoleChanged,
            $this->target,
        );

        $this->record(
            $this->admin,
            AuditAction::UserDeactivated,
            $this->target,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([
            AuditAction::UserDeactivated->value,
            AuditAction::UserRoleChanged->value,
            AuditAction::UserCreated->value,
        ], array_column($result['data'], 'action'));
    }

    public function test_other_accounts_history_is_excluded(): void
    {
        $this->record(
            $this->other,
            AuditAction::UserLoginSucceeded,
        );

        $this->record(
            $this->admin,
            AuditAction::UserUpdated,
            $this->other,
        );

        $this->record(
            $this->target,
            AuditAction::UserLoginSucceeded,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertCount(1, $result['data']);

        $this->assertSame(
            AuditAction::UserLoginSucceeded->value,
            $result['data'][0]['action'],
        );
    }

    public function test_admin_actions_on_other_accounts_are_not_own_history(): void
    {
        $this->record(
            $this->admin,
            AuditAction::UserDeactivated,
            $this->target,
        );

        $result = $this->history()->forUser(
            $this->admin->id,
            null,
            null,
        );

        $this->assertSame([], $result['data']);
    }

    public function test_unrelated_audit_actions_are_excluded(): void
    {
        $this->record(
            $this->target,
            AuditAction::HttpRequest,
            $this->target,
        );

        $this->record(
            $this->admin,
            AuditAction::UserActivityViewed,
            $this->target,
        );

        $this->record(
            $this->target,
            AuditAction::UserLoginFailed,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([], $result['data']);
    }

    public function test_self_action_is_not_duplicated(): void
    {
        $this->record(
            $this->target,
            AuditAction::UserActivated,
            $this->target,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertCount(1, $result['data']);
    }

    public function test_password_reset_actions_are_included(): void
    {
        $this->record(
            $this->admin,
            AuditAction::UserPasswordResetRequested,
            $this->target,
        );

        $this->record(
            $this->target,
            AuditAction::PasswordResetCompleted,
            $this->target,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([
            AuditAction::PasswordResetCompleted->value,
            AuditAction::UserPasswordResetRequested->value,
        ], array_column($result['data'], 'action'));
    }

    public function test_profile_and_password_changes_are_included(): void
    {
        $this->record(
            $this->target,
            AuditAction::ProfileUpdated,
            $this->target,
        );

        $this->record(
            $this->target,
            AuditAction::PasswordChanged,
            $this->target,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([
            AuditAction::PasswordChanged->value,
            AuditAction::ProfileUpdated->value,
        ], array_column($result['data'], 'action'));
    }

    public function test_other_users_profile_and_password_changes_are_excluded(): void
    {
        $this->record(
            $this->other,
            AuditAction::ProfileUpdated,
            $this->other,
        );

        $this->record(
            $this->other,
            AuditAction::PasswordChanged,
            $this->other,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([], $result['data']);
    }

    public function test_failed_password_changes_are_excluded(): void
    {
        $this->record(
            $this->target,
            AuditAction::PasswordChangeFailed,
            $this->target,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertSame([], $result['data']);
    }

    public function test_history_exposes_only_allowed_fields(): void
    {
        $this->record(
            $this->admin,
            AuditAction::UserUpdated,
            $this->target,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $entry = $result['data'][0];

        $this->assertSame([
            'id',
            'occurred_at',
            'action',
            'actor',
        ], array_keys($entry));

        $this->assertSame([
            'type' => 'USER',
            'id' => (string) $this->admin->id,
            'name' => $this->admin->name,
        ], $entry['actor']);

        $this->assertStringEndsWith(
            'Z',
            $entry['occurred_at'],
        );
    }

    public function test_history_supports_date_filters(): void
    {
        $this->record(
            $this->target,
            AuditAction::UserLoginSucceeded,
        );

        $now = Carbon::now('UTC');

        $included = $this->history()->forUser(
            $this->target->id,
            $now->copy()->subDay(),
            $now->copy()->addDay(),
        );

        $this->assertCount(1, $included['data']);

        $excluded = $this->history()->forUser(
            $this->target->id,
            $now->copy()->addDay(),
            null,
        );

        $this->assertSame([], $excluded['data']);

        $excluded = $this->history()->forUser(
            $this->target->id,
            null,
            $now->copy()->subDay(),
        );

        $this->assertSame([], $excluded['data']);
    }

    public function test_history_respects_microsecond_boundaries(): void
    {
        $this->record(
            $this->target,
            AuditAction::UserLoginSucceeded,
        );

        $result = $this->history()->forUser(
            $this->target->id,
            null,
            null,
        );

        $this->assertCount(1, $result['data']);

        $id = $result['data'][0]['id'];

        $timestamp = DB::table('audit.audit_logs')
            ->where('id', $id)
            ->value('occurred_at');

        $this->assertNotNull($timestamp);

        $date = Carbon::parse((string) $timestamp, 'UTC');

        $included = $this->history()->forUser(
            $this->target->id,
            $date,
            $date,
        );

        $this->assertSame([$id], array_column($included['data'], 'id'));

        $after = $this->history()->forUser(
            $this->target->id,
            $date->copy()->addMicrosecond(),
            null,
        );

        $this->assertSame([], $after['data']);

        $before = $this->history()->forUser(
            $this->target->id,
            null,
            $date->copy()->subMicrosecond(),
        );

        $this->assertSame([], $before['data']);
    }

    public function test_history_supports_cursor_pagination(): void
    {
        for ($i = 0; $i < 5; $i++) {
            $this->record(
                $this->target,
                AuditAction::UserLoginSucceeded,
            );
        }

        $first = $this->history()->forUser(
            $this->target->id,
            null,
            null,
            2,
        );

        $this->assertCount(2, $first['data']);
        $this->assertNotNull($first['next_cursor']);
        $this->assertNull($first['prev_cursor']);

        $second = $this->history()->forUser(
            $this->target->id,
            null,
            null,
            2,
            $first['next_cursor'],
        );

        $this->assertCount(2, $second['data']);
        $this->assertNotNull($second['next_cursor']);
        $this->assertNotNull($second['prev_cursor']);

        $third = $this->history()->forUser(
            $this->target->id,
            null,
            null,
            2,
            $second['next_cursor'],
        );

        $this->assertCount(1, $third['data']);
        $this->assertNull($third['next_cursor']);

        $ids = array_merge(
            array_column($first['data'], 'id'),
            array_column($second['data'], 'id'),
            array_column($third['data'], 'id'),
        );

        $this->assertCount(5, array_unique($ids));

        $sorted = $ids;
        rsort($sorted);

        $this->assertSame($sorted, $ids);

        $previous = $this->history()->forUser(
            $this->target->id,
            null,
            null,
            2,
            $second['prev_cursor'],
        );

        $this->assertSame(
            $first['data'],
            $previous['data'],
        );
    }
}
