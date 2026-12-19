<?php

namespace App\Modules\Users\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;

/**
 * Mon compte : l'utilisateur ne change que son nom. Son email et son role sont geres
 * par l'administrateur (gestion des utilisateurs) : refuses ici, jamais ignores en silence.
 */
class UpdateProfileRequest extends FormRequest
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
            'name' => ['required', 'string', 'max:255'],
            'email' => ['prohibited'],
            'role' => ['prohibited'],
        ];
    }

    /**
     * Nom sans espaces en trop : "  Nora  " devient "Nora", et un nom vide est refuse.
     */
    protected function prepareForValidation(): void
    {
        if (is_string($this->input('name'))) {
            $this->merge(['name' => trim($this->input('name'))]);
        }
    }
}
