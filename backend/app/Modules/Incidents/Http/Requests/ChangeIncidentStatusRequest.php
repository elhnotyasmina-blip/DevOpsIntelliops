<?php

namespace App\Modules\Incidents\Http\Requests;

use App\Modules\Incidents\Enums\IncidentStatus;
use Illuminate\Validation\Rule;

class ChangeIncidentStatusRequest extends IncidentRequest
{
    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [
            'status' => ['required', Rule::enum(IncidentStatus::class)],
        ];
    }

    public function newStatus(): IncidentStatus
    {
        return IncidentStatus::from((string) $this->validated('status'));
    }
}
