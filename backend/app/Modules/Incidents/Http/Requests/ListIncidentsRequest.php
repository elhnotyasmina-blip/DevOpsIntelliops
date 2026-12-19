<?php

namespace App\Modules\Incidents\Http\Requests;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Sources\Contracts\EventCatalog;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

/**
 * Filtres de la liste des incidents. Tous facultatifs, combinables.
 * Memes noms que la liste des demandes de validation (search, sort_by, per_page...).
 */
class ListIncidentsRequest extends FormRequest
{
    public const SORTS = ['updated_at', 'last_seen_at', 'first_seen_at', 'severity', 'id'];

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
            // Numero (12 ou INC-00012), composant ou titre
            'search' => ['sometimes', 'required', 'string', 'max:255', 'not_regex:/\x00/'],
            // Onglet : open = OPEN + ACKNOWLEDGED ; closed = RESOLVED + CLOSED
            'state' => ['sometimes', 'required', Rule::in(['open', 'closed'])],
            'status' => ['sometimes', 'required', Rule::enum(IncidentStatus::class)],
            'severity' => ['sometimes', 'required', Rule::enum(Severity::class)->only(Severity::forIncident())],
            'type' => ['sometimes', 'required', Rule::enum(IncidentType::class)],
            'environment' => ['sometimes', 'required', Rule::enum(Environment::class)],
            'source' => ['sometimes', 'required', Rule::in(app(EventCatalog::class)->sourceTypes())],
            'awaiting_approval' => ['sometimes', 'required', 'boolean'],
            'sort_by' => ['sometimes', 'required', Rule::in(self::SORTS)],
            'sort_direction' => ['sometimes', 'required', Rule::in(['asc', 'desc'])],
            'page' => ['sometimes', 'required', 'integer', 'min:1', 'max:2147483647'],
            'per_page' => ['sometimes', 'required', 'integer', Rule::in([10, 25, 50])],
        ];
    }
}
