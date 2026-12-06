<?php

namespace App\Modules\Users\Http\Requests;

use App\Modules\Users\Models\User;
use Illuminate\Foundation\Http\FormRequest;

class ManageInvitationRequest extends FormRequest
{
    protected function prepareForValidation(): void
    {
        $userId = (string) $this->route('user');

        abort_unless(
            ctype_digit($userId)
            && filter_var(
                $userId,
                FILTER_VALIDATE_INT,
                ['options' => ['min_range' => 1]],
            ) !== false,
            404,
        );
    }

    public function authorize(): bool
    {
        return $this->user()?->can('create', User::class) ?? false;
    }

    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [];
    }
}
