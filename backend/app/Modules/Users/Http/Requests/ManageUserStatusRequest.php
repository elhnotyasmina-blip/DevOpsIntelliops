<?php

namespace App\Modules\Users\Http\Requests;

use App\Modules\Users\Models\User;
use Illuminate\Foundation\Http\FormRequest;

class ManageUserStatusRequest extends FormRequest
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
        return [];
    }
}
