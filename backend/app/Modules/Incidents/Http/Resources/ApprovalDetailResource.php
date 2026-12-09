<?php

namespace App\Modules\Incidents\Http\Resources;

use App\Modules\Incidents\Models\Approval;
use Illuminate\Http\Request;

/**
 * @mixin Approval
 */
class ApprovalDetailResource extends ApprovalListResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        /** @var Approval $approval */
        $approval = $this->resource;

        return [
            ...parent::toArray($request),
            'evidence' => $approval->evidence,
            'comment' => $approval->comment,
        ];
    }
}
