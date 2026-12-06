<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\ApprovalStatistics;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Tests\TestCase;

class EloquentApprovalStatisticsTest extends TestCase
{
    use RefreshDatabase;

    private int $firstUserId;

    private int $secondUserId;

    protected function setUp(): void
    {
        parent::setUp();

        $this->firstUserId = User::factory()->create()->id;
        $this->secondUserId = User::factory()->create()->id;
    }

    private function statistics(): ApprovalStatistics
    {
        return app(ApprovalStatistics::class);
    }

    private function decision(
        int $userId,
        ApprovalStatus $status,
        Carbon $date,
    ): void {
        Approval::factory()->create([
            'status' => $status,
            'decided_by' => $userId,
            'decided_at' => $date,
        ]);
    }

    public function test_empty_statistics_return_zero(): void
    {
        $this->assertSame([
            'approved_actions' => 0,
            'rejected_actions' => 0,
        ], $this->statistics()->forUser($this->firstUserId));
    }

    public function test_approved_and_rejected_decisions_are_counted(): void
    {
        $this->decision($this->firstUserId, ApprovalStatus::Approved, now());
        $this->decision($this->firstUserId, ApprovalStatus::Approved, now());
        $this->decision($this->firstUserId, ApprovalStatus::Approved, now());
        $this->decision($this->firstUserId, ApprovalStatus::Rejected, now());

        $this->assertSame([
            'approved_actions' => 3,
            'rejected_actions' => 1,
        ], $this->statistics()->forUser($this->firstUserId));
    }

    public function test_other_users_decisions_are_excluded(): void
    {
        $this->decision($this->firstUserId, ApprovalStatus::Approved, now());

        $this->decision($this->secondUserId, ApprovalStatus::Approved, now());
        $this->decision($this->secondUserId, ApprovalStatus::Rejected, now());

        $this->assertSame([
            'approved_actions' => 1,
            'rejected_actions' => 0,
        ], $this->statistics()->forUser($this->firstUserId));
    }

    public function test_pending_approvals_are_not_counted(): void
    {
        Approval::factory()->count(3)->create();

        $this->decision($this->firstUserId, ApprovalStatus::Rejected, now());

        $this->assertSame([
            'approved_actions' => 0,
            'rejected_actions' => 1,
        ], $this->statistics()->forUser($this->firstUserId));
    }

    public function test_decisions_are_filtered_by_date_range(): void
    {
        $from = Carbon::parse('2026-11-29 12:00:00', 'UTC');
        $to = Carbon::parse('2026-12-06 12:00:00', 'UTC');

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Approved,
            $from->copy()->subSecond(),
        );

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Approved,
            $from->copy()->addDay(),
        );

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Rejected,
            $to->copy()->subDay(),
        );

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Rejected,
            $to->copy()->addSecond(),
        );

        $this->assertSame([
            'approved_actions' => 1,
            'rejected_actions' => 1,
        ], $this->statistics()->forUser($this->firstUserId, $from, $to));
    }

    public function test_date_boundaries_are_inclusive(): void
    {
        $from = Carbon::parse('2026-11-29 12:00:00', 'UTC');
        $to = Carbon::parse('2026-12-06 12:00:00', 'UTC');

        $this->decision($this->firstUserId, ApprovalStatus::Approved, $from);
        $this->decision($this->firstUserId, ApprovalStatus::Rejected, $to);

        $this->assertSame([
            'approved_actions' => 1,
            'rejected_actions' => 1,
        ], $this->statistics()->forUser($this->firstUserId, $from, $to));
    }

    public function test_fractional_date_boundaries_are_respected(): void
    {
        $date = Carbon::parse('2026-12-06 12:00:00', 'UTC');

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Approved,
            $date,
        );

        $this->assertSame([
            'approved_actions' => 1,
            'rejected_actions' => 0,
        ], $this->statistics()->forUser(
            $this->firstUserId,
            $date,
            $date,
        ));

        $this->assertSame([
            'approved_actions' => 0,
            'rejected_actions' => 0,
        ], $this->statistics()->forUser(
            $this->firstUserId,
            $date->copy()->addMicrosecond(),
            null,
        ));

        $this->assertSame([
            'approved_actions' => 0,
            'rejected_actions' => 0,
        ], $this->statistics()->forUser(
            $this->firstUserId,
            null,
            $date->copy()->subMicrosecond(),
        ));
    }

    public function test_all_time_statistics_include_old_decisions(): void
    {
        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Approved,
            now()->subYear(),
        );

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Rejected,
            now(),
        );

        $this->assertSame([
            'approved_actions' => 1,
            'rejected_actions' => 1,
        ], $this->statistics()->forUser($this->firstUserId));
    }

    public function test_upper_date_boundary_excludes_future_decisions(): void
    {
        $to = Carbon::parse('2026-12-06 12:00:00', 'UTC');

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Approved,
            $to->copy()->subDay(),
        );

        $this->decision(
            $this->firstUserId,
            ApprovalStatus::Rejected,
            $to->copy()->addDay(),
        );

        $this->assertSame([
            'approved_actions' => 1,
            'rejected_actions' => 0,
        ], $this->statistics()->forUser($this->firstUserId, null, $to));
    }
}
