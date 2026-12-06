<?php

namespace App\Modules\Notifications\Http\Requests;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Models\NotificationRule;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;
use Illuminate\Validation\Validator;

/**
 * Nouvelle regle : "incidents de ce type (ou de tous les types), a partir de cette gravite,
 * envoyes sur ce canal". Active par defaut.
 */
class StoreNotificationRuleRequest extends FormRequest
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
            // Absent ou null : la regle vaut pour tous les types d'incident
            'incident_type' => ['sometimes', 'nullable', Rule::enum(IncidentType::class)],
            'min_severity' => ['required', Rule::enum(Severity::class)],
            'channel' => ['required', Rule::enum(Channel::class)],
            'is_active' => ['sometimes', 'boolean'],
        ];
    }

    /**
     * @return array<int, callable(Validator): void>
     */
    public function after(): array
    {
        return [
            function (Validator $validator): void {
                if ($validator->errors()->isNotEmpty()) {
                    return;
                }

                $type = $this->input('incident_type');

                if (NotificationRule::duplicateExists(
                    $type === null ? null : IncidentType::from((string) $type),
                    Channel::from((string) $this->input('channel')),
                )) {
                    $validator->errors()->add('channel',
                        'A rule already exists for this incident type and channel: update it instead.');
                }
            },
        ];
    }
}
