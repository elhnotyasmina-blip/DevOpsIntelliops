<?php

namespace App\Modules\Users\Services;

use App\Modules\Audit\Contracts\UserAccountHistory;
use App\Modules\Incidents\Contracts\ApprovalStatistics;
use App\Modules\Users\Models\User;
use Illuminate\Support\Carbon;

class UserActivityService
{
    public function __construct(
        private readonly ApprovalStatistics $approvals,
        private readonly UserAccountHistory $history,
    ) {}

    /**
     * @return array<string, mixed>
     */
    public function forUser(
        User $user,
        string $period = '30d',
        int $perPage = 20,
        ?string $cursor = null,
    ): array {
        $to = Carbon::now('UTC')->startOfSecond();

        $from = match ($period) {
            '7d' => $to->copy()->subDays(7),
            '30d' => $to->copy()->subDays(30),
            '90d' => $to->copy()->subDays(90),
            default => null,
        };

        $counts = $this->approvals->forUser(
            $user->getKey(),
            $from,
            $to,
        );

        $approved = $counts['approved_actions'];
        $rejected = $counts['rejected_actions'];
        $total = $approved + $rejected;

        $approvedPercentage = $total === 0
            ? 0.0
            : round(($approved / $total) * 100, 2);

        $rejectedPercentage = $total === 0
            ? 0.0
            : round(100 - $approvedPercentage, 2);

        return [
            'period' => $period,
            'from' => $from?->toIso8601ZuluString(),
            'to' => $to->toIso8601ZuluString(),

            'statistics' => [
                'approved_actions' => $approved,
                'rejected_actions' => $rejected,
                'total_decisions' => $total,
                'incidents_updated' => null,
            ],

            'decision_distribution' => [
                'approved_percentage' => $approvedPercentage,
                'rejected_percentage' => $rejectedPercentage,
            ],

            'history' => $this->history->forUser(
                $user->getKey(),
                $from,
                $to,
                $perPage,
                $cursor,
            ),
        ];
    }
}
