<?php

namespace App\Modules\Incidents\Http\Resources;

use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Services\ApprovalExpiration;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Gate;

/**
 * @mixin Approval
 */
class ApprovalListResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        /** @var Approval $approval */
        $approval = $this->resource;

        $expiration = app(ApprovalExpiration::class);
        $isExpired = $expiration->isExpired($approval);
        $user = $request->user();

        return [
            'id' => $approval->id,
            'incident_id' => $approval->incident_id,
            'incident' => [
                'id' => $approval->incident->id,
                'title' => $approval->incident->title,
                'type' => $approval->incident->type->value,
                'severity' => $approval->incident->severity->value,
                'status' => $approval->incident->status->value,
                'component' => $approval->incident->component,
                'environment' => $approval->incident->environment->value,
            ],
            'action' => $approval->action,
            'risk' => $approval->risk->value,
            'status' => $approval->status->value,
            'decided_by' => $approval->decided_by,
            'decided_at' => $approval->decided_at?->copy()->utc()->toIso8601ZuluString(),
            'created_at' => $this->formatTimestamp($approval->getAttribute('created_at')),
            'updated_at' => $this->formatTimestamp($approval->getAttribute('updated_at')),
            'expires_at' => $expiration->expiresAt($approval)->utc()->toIso8601ZuluString(),
            'is_expired' => $isExpired,
            'can_decide' => $user instanceof HasRole
                && ! $isExpired
                && Gate::forUser($user)->allows('decide', $approval),
        ];
    }

    private function formatTimestamp(mixed $value): ?string
    {
        return $value instanceof Carbon
            ? $value->copy()->utc()->toIso8601ZuluString()
            : null;
    }
}
