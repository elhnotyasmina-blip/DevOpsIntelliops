<?php

namespace App\Modules\Users\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rules\Password;

/**
 * Mon compte : changer son mot de passe. Le mot de passe actuel est verifie par le
 * controleur (un echec est trace dans le journal d'audit).
 */
class UpdatePasswordRequest extends FormRequest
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
            'current_password' => ['required', 'string', 'max:72'],
            'password' => [
                'required',
                'string',
                'confirmed',
                'max:72',
                'different:current_password',
                // Regle commune a tous les mots de passe (UsersServiceProvider)
                Password::defaults(),
            ],
        ];
    }
}
