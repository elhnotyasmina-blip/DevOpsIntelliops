<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Contracts\ApprovalStatistics;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Models\Approval;
use DateTimeInterface;
use Illuminate\Support\Carbon;

class EloquentApprovalStatistics implements ApprovalStatistics
{
    /**
     * @return array{
     *     approved_actions: int,
     *     rejected_actions: int
     * }
     */
    public function forUser(
        int $userId,
        ?DateTimeInterface $from = null,
        ?DateTimeInterface $to = null,
    ): array {
        $query = Approval::query()
            ->where('decided_by', $userId)
            ->whereNotNull('decided_at')
            ->whereIn('status', [
                ApprovalStatus::Approved->value,
                ApprovalStatus::Rejected->value,
            ]);

        if ($from !== null) {
            $query->where('decided_at', '>=', Carbon::instance($from)->utc()->format('Y-m-d H:i:s.u'));
        }

        if ($to !== null) {
            $query->where('decided_at', '<=', Carbon::instance($to)->utc()->format('Y-m-d H:i:s.u'));
        }

        $counts = $query
            ->selectRaw('status, COUNT(*) AS total')
            ->groupBy('status')
            ->pluck('total', 'status');

        return [
            'approved_actions' => (int) $counts->get(
                ApprovalStatus::Approved->value,
                0,
            ),
            'rejected_actions' => (int) $counts->get(
                ApprovalStatus::Rejected->value,
                0,
            ),
        ];
    }
}
