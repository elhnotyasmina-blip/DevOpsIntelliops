<?php

namespace App\Modules\Sources\Http\Requests;

use App\Modules\Sources\Models\Source;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

/**
 * Modifier une source : son nom, et l'activer ou la mettre en pause (maintenance).
 * Le type ne change pas : les evenements deja recus restent rattaches au bon outil.
 * Pour un autre outil, creer une autre source.
 */
class UpdateSourceRequest extends FormRequest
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
        $source = $this->route('source');

        return [
            'name' => ['sometimes', 'string', 'max:100',
                Rule::unique('sources', 'name')->ignore($source instanceof Source ? $source->id : null)],
            'is_active' => ['sometimes', 'boolean'],
            'type' => ['prohibited'],
        ];
    }

    protected function prepareForValidation(): void
    {
        if (is_string($this->input('name'))) {
            $this->merge(['name' => trim($this->input('name'))]);
        }
    }
}
