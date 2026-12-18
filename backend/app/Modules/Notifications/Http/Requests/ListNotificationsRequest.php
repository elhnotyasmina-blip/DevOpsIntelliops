<?php

namespace App\Modules\Notifications\Http\Requests;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

class ListNotificationsRequest extends FormRequest
{
    /**
     * L'acces est deja controle par la route (NotificationLogPolicy::viewAny).
     */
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
            'unread' => ['sometimes', 'required', 'boolean'],
            'has_approval' => ['sometimes', 'required', 'boolean'],
            'severity' => ['sometimes', 'required', Rule::enum(Severity::class)],
            'incident_type' => ['sometimes', 'required', Rule::enum(IncidentType::class)],
            'channel' => ['sometimes', 'required', Rule::enum(Channel::class)],
            'status' => ['sometimes', 'required', Rule::enum(NotificationStatus::class)],
            'page' => ['sometimes', 'required', 'integer', 'min:1', 'max:2147483647'],
            'per_page' => ['sometimes', 'required', 'integer', Rule::in([10, 25, 50])],
        ];
    }
}
