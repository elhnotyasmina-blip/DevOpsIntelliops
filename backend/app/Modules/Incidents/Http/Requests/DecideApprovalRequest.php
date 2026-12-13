<?php

namespace App\Modules\Incidents\Http\Requests;

use App\Modules\Incidents\Enums\ApprovalStatus;
use Illuminate\Validation\Rule;

class DecideApprovalRequest extends ShowApprovalRequest
{
    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [
            'decision' => [
                'required',
                Rule::enum(ApprovalStatus::class)->only([
                    ApprovalStatus::Approved,
                    ApprovalStatus::Rejected,
                ]),
            ],
            'comment' => ['sometimes', 'nullable', 'string', 'max:2000', 'not_regex:/\x00/'],
            'decided_by' => ['prohibited'],
            'decided_at' => ['prohibited'],
            'status' => ['prohibited'],
            'incident_id' => ['prohibited'],
            'action' => ['prohibited'],
            'risk' => ['prohibited'],
            'evidence' => ['prohibited'],
        ];
    }
}
