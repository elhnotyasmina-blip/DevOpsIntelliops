<?php

namespace App\Modules\Notifications\Http\Requests;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Enums\Channel;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

/**
 * Filtres de la liste des regles (tous facultatifs).
 * incident_type=PIPELINE : les regles qui s'appliquent aux incidents PIPELINE, donc aussi
 * celles qui valent pour tous les types.
 */
class ListNotificationRulesRequest extends FormRequest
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
            'incident_type' => ['sometimes', Rule::enum(IncidentType::class)],
            'channel' => ['sometimes', Rule::enum(Channel::class)],
            'is_active' => ['sometimes', 'boolean'],
        ];
    }

    /**
     * Filtres valides, prets pour la requete.
     *
     * @return array{incident_type?: IncidentType, channel?: Channel, is_active?: bool}
     */
    public function filters(): array
    {
        $filters = [];

        if ($this->has('incident_type')) {
            $filters['incident_type'] = IncidentType::from((string) $this->validated('incident_type'));
        }

        if ($this->has('channel')) {
            $filters['channel'] = Channel::from((string) $this->validated('channel'));
        }

        if ($this->has('is_active')) {
            $filters['is_active'] = $this->boolean('is_active');
        }

        return $filters;
    }
}
