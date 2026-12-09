<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Models\Approval;
use Illuminate\Support\Carbon;
use LogicException;

class ApprovalExpiration
{
    public function expiresAt(Approval $approval): Carbon
    {
        $createdAt = $approval->getAttribute('created_at');

        if (! $createdAt instanceof Carbon) {
            throw new LogicException('Approval creation timestamp is missing.');
        }

        return $createdAt->copy()->addMinutes(
            (int) config('incidents.approval_ttl_minutes')
        );
    }

    public function isExpired(Approval $approval): bool
    {
        return $approval->isPending()
            && now()->greaterThanOrEqualTo($this->expiresAt($approval));
    }
}
