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
 * Modifier une regle : seuls les champs envoyes changent. Le resultat ne doit pas
 * doubler une autre regle (meme type d'incident et meme canal).
 */
class UpdateNotificationRuleRequest extends FormRequest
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
            'incident_type' => ['sometimes', 'nullable', Rule::enum(IncidentType::class)],
            'min_severity' => ['sometimes', Rule::enum(Severity::class)],
            'channel' => ['sometimes', Rule::enum(Channel::class)],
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
                $rule = $this->route('rule');

                if ($validator->errors()->isNotEmpty() || ! $rule instanceof NotificationRule) {
                    return;
                }

                $type = $this->exists('incident_type')
                    ? ($this->input('incident_type') === null ? null : IncidentType::from((string) $this->input('incident_type')))
                    : $rule->incident_type;
                $channel = $this->has('channel')
                    ? Channel::from((string) $this->input('channel'))
                    : $rule->channel;

                if (NotificationRule::duplicateExists($type, $channel, $rule->id)) {
                    $validator->errors()->add('channel',
                        'A rule already exists for this incident type and channel: update it instead.');
                }
            },
        ];
    }
}
