<?php

namespace App\Modules\Users\Http\Requests;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

class UpdateUserRequest extends FormRequest
{
    public function authorize(): bool
    {
        return $this->user()?->can('update', User::class) ?? false;
    }

    protected function prepareForValidation(): void
    {
        $id = (string) $this->route('user');

        abort_unless(
            ctype_digit($id)
            && filter_var(
                $id,
                FILTER_VALIDATE_INT,
                ['options' => ['min_range' => 1]]
            ) !== false,
            404,
        );
    }

    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [
            'name' => [
                'sometimes',
                'required',
                'string',
                'max:255',
            ],

            'email' => [
                'sometimes',
                'required',
                'string',
                'email',
                'max:255',
                Rule::unique(User::class, 'email')
                    ->ignore((int) $this->route('user')),
            ],

            'role' => [
                'sometimes',
                'required',
                Rule::enum(Role::class),
            ],

            'status' => ['missing'],
            'password' => ['missing'],
            'password_confirmation' => ['missing'],
            'has_activated' => ['missing'],
            'activated_at' => ['missing'],
            'created_at' => ['missing'],
            'created_by' => ['missing'],
            'last_login_at' => ['missing'],
            'email_verified_at' => ['missing'],
            'remember_token' => ['missing'],
        ];
    }
}
