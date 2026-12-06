<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Audit\Contracts\UserAccountHistory;
use App\Modules\Incidents\Contracts\ApprovalStatistics;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Tests\TestCase;

class UserActivityTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();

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
        return "/api/v1/users/{$user->id}/activity";
    }

    public function test_guest_cannot_view_user_activity(): void
    {
        $this->getJson($this->endpoint($this->target()))
            ->assertUnauthorized();
    }

    public function test_non_admin_cannot_view_user_activity(): void
    {
        $user = $this->target();

        $this->actingAs($user)
            ->getJson($this->endpoint($user))
            ->assertForbidden();
    }

    public function test_inactive_admin_cannot_view_user_activity(): void
    {
        $admin = User::factory()->inactive()->create([
            'role' => Role::Admin,
        ]);

        $this->actingAs($admin)
            ->getJson($this->endpoint($this->target()))
            ->assertUnauthorized();
    }

    public function test_admin_can_view_empty_activity(): void
    {
        $this->actingAs($this->admin())
            ->getJson($this->endpoint($this->target()))
            ->assertOk()
            ->assertJsonPath('data.period', '30d')
            ->assertJsonPath('data.statistics.approved_actions', 0)
            ->assertJsonPath('data.statistics.rejected_actions', 0)
            ->assertJsonPath('data.statistics.total_decisions', 0)
            ->assertJsonPath('data.statistics.incidents_updated', null)
            ->assertJsonPath(
                'data.decision_distribution.approved_percentage',
                0,
            )
            ->assertJsonPath(
                'data.decision_distribution.rejected_percentage',
                0,
            )
            ->assertJsonPath('data.history.data', [])
            ->assertJsonPath('data.history.next_cursor', null)
            ->assertJsonPath('data.history.prev_cursor', null);
    }

    public function test_activity_calculates_decision_distribution(): void
    {
        $target = $this->target();

        $this->mock(ApprovalStatistics::class)
            ->shouldReceive('forUser')
            ->once()
            ->withArgs(fn ($id, $from, $to): bool => $id === $target->id
                && $from !== null
                && $to !== null
            )
            ->andReturn([
                'approved_actions' => 18,
                'rejected_actions' => 6,
            ]);

        $this->actingAs($this->admin())
            ->getJson($this->endpoint($target))
            ->assertOk()
            ->assertJsonPath('data.statistics.approved_actions', 18)
            ->assertJsonPath('data.statistics.rejected_actions', 6)
            ->assertJsonPath('data.statistics.total_decisions', 24)
            ->assertJsonPath(
                'data.decision_distribution.approved_percentage',
                75,
            )
            ->assertJsonPath(
                'data.decision_distribution.rejected_percentage',
                25,
            );
    }

    public function test_activity_rounds_percentages_consistently(): void
    {
        $this->mock(ApprovalStatistics::class)
            ->shouldReceive('forUser')
            ->once()
            ->andReturn([
                'approved_actions' => 1,
                'rejected_actions' => 2,
            ]);

        $this->actingAs($this->admin())
            ->getJson($this->endpoint($this->target()))
            ->assertOk()
            ->assertJsonPath(
                'data.decision_distribution.approved_percentage',
                33.33,
            )
            ->assertJsonPath(
                'data.decision_distribution.rejected_percentage',
                66.67,
            );
    }

    public function test_all_supported_periods_are_accepted(): void
    {
        $admin = $this->admin();
        $target = $this->target();

        $this->actingAs($admin);

        foreach (['7d', '30d', '90d', 'all'] as $period) {
            $this->getJson(
                $this->endpoint($target).'?period='.$period
            )
                ->assertOk()
                ->assertJsonPath('data.period', $period);
        }
    }

    public function test_period_uses_utc_rolling_dates(): void
    {
        $this->travelTo(
            Carbon::parse(
                '2026-12-06 12:00:00',
                'UTC',
            )
        );

        $this->actingAs($this->admin())
            ->getJson($this->endpoint($this->target()).'?period=7d')
            ->assertOk()
            ->assertJsonPath('data.from', '2026-11-29T12:00:00.000000Z')
            ->assertJsonPath('data.to', '2026-12-06T12:00:00.000000Z');

        $this->travelBack();
    }

    public function test_all_period_has_no_lower_date_boundary(): void
    {
        $this->actingAs($this->admin())
            ->getJson($this->endpoint($this->target()).'?period=all')
            ->assertOk()
            ->assertJsonPath('data.from', null);
    }

    public function test_invalid_period_is_rejected(): void
    {
        $this->actingAs($this->admin())
            ->getJson($this->endpoint($this->target()).'?period=365d')
            ->assertUnprocessable()
            ->assertJsonValidationErrors('period');
    }

    public function test_invalid_page_sizes_are_rejected(): void
    {
        $this->actingAs($this->admin());

        $endpoint = $this->endpoint($this->target());

        foreach (['0', '51', '-1', 'abc', '1.5'] as $size) {
            $this->getJson($endpoint.'?per_page='.$size)
                ->assertUnprocessable()
                ->assertJsonValidationErrors('per_page');
        }
    }

    public function test_invalid_cursor_is_rejected(): void
    {
        $this->actingAs($this->admin())
            ->getJson(
                $this->endpoint($this->target()).'?cursor=invalid'
            )
            ->assertUnprocessable()
            ->assertJsonValidationErrors('cursor');
    }

    public function test_cursor_with_invalid_id_is_rejected(): void
    {
        $cursor = rtrim(strtr(base64_encode(json_encode([
            'id' => -1,
            '_pointsToNextItems' => true,
        ], JSON_THROW_ON_ERROR)), '+/', '-_'), '=');

        $this->actingAs($this->admin())
            ->getJson(
                $this->endpoint($this->target()).'?cursor='.$cursor
            )
            ->assertUnprocessable()
            ->assertJsonValidationErrors('cursor');
    }

    public function test_missing_user_returns_not_found(): void
    {
        $this->actingAs($this->admin())
            ->getJson('/api/v1/users/999999999/activity')
            ->assertNotFound();
    }

    public function test_out_of_range_user_id_returns_not_found(): void
    {
        $this->actingAs($this->admin())
            ->getJson(
                '/api/v1/users/999999999999999999999999/activity'
            )
            ->assertNotFound();
    }

    public function test_admin_can_view_pending_user_activity(): void
    {
        $target = User::factory()->pending()->create();

        $this->actingAs($this->admin())
            ->getJson($this->endpoint($target))
            ->assertOk();
    }

    public function test_admin_can_view_inactive_user_activity(): void
    {
        $target = User::factory()->inactive()->create();

        $this->actingAs($this->admin())
            ->getJson($this->endpoint($target))
            ->assertOk();
    }

    public function test_history_is_returned_from_public_contract(): void
    {
        $admin = $this->admin();
        $target = $this->target();

        $history = [
            'data' => [
                [
                    'id' => 10,
                    'occurred_at' => '2026-12-01T10:00:00Z',
                    'action' => AuditAction::UserCreated->value,
                    'actor' => [
                        'type' => 'USER',
                        'id' => (string) $admin->id,
                        'name' => $admin->name,
                    ],
                ],
            ],
            'next_cursor' => null,
            'prev_cursor' => null,
        ];

        $this->mock(UserAccountHistory::class)
            ->shouldReceive('forUser')
            ->once()
            ->withArgs(fn ($id, $from, $to, $size, $cursor): bool => $id === $target->id
                && $from === null
                && $to !== null
                && $size === 10
                && $cursor === null
            )
            ->andReturn($history);

        $this->actingAs($admin)
            ->getJson(
                $this->endpoint($target).'?period=all&per_page=10'
            )
            ->assertOk()
            ->assertJsonPath('data.history', $history);
    }

    public function test_activity_consultation_is_audited(): void
    {
        $this->actingAs($this->admin())
            ->getJson($this->endpoint($this->target()))
            ->assertOk();

        $this->audit->assertRecorded(
            AuditAction::UserActivityViewed
        );
    }

    public function test_activity_is_not_disclosed_when_audit_fails(): void
    {
        $admin = $this->admin();
        $target = $this->target();

        $this->audit->failNextWrites();

        $this->actingAs($admin)
            ->getJson($this->endpoint($target))
            ->assertInternalServerError()
            ->assertJsonMissingPath('data.statistics')
            ->assertJsonMissingPath('data.history');
    }
}
