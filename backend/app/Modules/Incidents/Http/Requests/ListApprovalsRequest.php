<?php

namespace App\Modules\Incidents\Http\Requests;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

class ListApprovalsRequest extends FormRequest
{
    public function authorize(): bool
    {
        return true;
    }

    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [
            'search' => ['sometimes', 'required', 'string', 'max:255', 'not_regex:/\x00/'],
            'status' => ['sometimes', 'required', Rule::enum(ApprovalStatus::class)],
            'risk' => ['sometimes', 'required', Rule::enum(Severity::class)],
            'incident_type' => ['sometimes', 'required', Rule::enum(IncidentType::class)],
            'sort_by' => ['sometimes', 'required', Rule::in(['created_at', 'decided_at', 'risk'])],
            'sort_direction' => ['sometimes', 'required', Rule::in(['asc', 'desc'])],
            'page' => ['sometimes', 'required', 'integer', 'min:1', 'max:2147483647'],
            'per_page' => ['sometimes', 'required', 'integer', Rule::in([10, 25, 50])],
        ];
    }
}
