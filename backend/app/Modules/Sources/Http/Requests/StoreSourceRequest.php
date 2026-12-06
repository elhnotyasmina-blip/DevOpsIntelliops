<?php

namespace App\Modules\Sources\Http\Requests;

use App\Modules\Sources\Enums\SourceType;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

/**
 * Nouvelle source. Une seule source par type d'outil (le contrat d'echange designe la source
 * par son type). Inactive par defaut : l'administrateur l'active quand l'outil est branche.
 */
class StoreSourceRequest extends FormRequest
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
            'name' => ['required', 'string', 'max:100', Rule::unique('sources', 'name')],
            'type' => ['required', Rule::enum(SourceType::class), Rule::unique('sources', 'type')],
            'is_active' => ['sometimes', 'boolean'],
        ];
    }

    protected function prepareForValidation(): void
    {
        if (is_string($this->input('name'))) {
            $this->merge(['name' => trim($this->input('name'))]);
        }
    }
}
