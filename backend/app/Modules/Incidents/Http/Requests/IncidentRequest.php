<?php

namespace App\Modules\Incidents\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;

/**
 * Un incident designe par son numero dans l'adresse. Un numero invalide : 404.
 */
class IncidentRequest extends FormRequest
{
    public function authorize(): bool
    {
        return true;
    }

    protected function prepareForValidation(): void
    {
        $id = $this->route('incident');

        abort_unless(
            is_string($id)
            && ctype_digit($id)
            && filter_var($id, FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]) !== false,
            404
        );
    }

    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [];
    }

    public function incidentId(): int
    {
        return (int) $this->route('incident');
    }
}
