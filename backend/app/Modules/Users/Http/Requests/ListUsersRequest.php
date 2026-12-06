<?php

namespace App\Modules\Users\Http\Requests;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

class ListUsersRequest extends FormRequest
{
    public function authorize(): bool
    {
        return $this->user()?->can('viewAny', User::class) ?? false;
    }

    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [
            'search' => ['sometimes', 'string', 'max:255', 'not_regex:/\x00/'],
            'role' => [
                'sometimes',
                'string',
                Rule::in([...array_column(Role::cases(), 'value'), 'NONE']),
            ],
            'status' => ['sometimes', Rule::enum(UserStatus::class)],
            'sort_by' => [
                'sometimes',
                Rule::in(['name', 'created_at', 'last_login_at']),
            ],
            'sort_direction' => ['sometimes', Rule::in(['asc', 'desc'])],
            'per_page' => ['sometimes', 'integer', Rule::in([10, 25, 50])],
            'page' => ['sometimes', 'integer', 'min:1', 'max:2147483647'],
        ];
    }
}
