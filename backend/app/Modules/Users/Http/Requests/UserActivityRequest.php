<?php

namespace App\Modules\Users\Http\Requests;

use App\Modules\Users\Models\User;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Pagination\Cursor;
use Illuminate\Validation\Rule;

class UserActivityRequest extends FormRequest
{
    public function authorize(): bool
    {
        return $this->user()?->can('viewAny', User::class) ?? false;
    }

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

    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        return [
            'period' => [
                'sometimes',
                'required',
                'string',
                Rule::in(['7d', '30d', '90d', 'all']),
            ],
            'per_page' => [
                'sometimes',
                'required',
                'integer',
                'min:1',
                'max:50',
            ],
            'cursor' => [
                'sometimes',
                'required',
                'string',
                'max:512',
                function (string $attribute, mixed $value, \Closure $fail): void {
                    if (! is_string($value)) {
                        return;
                    }

                    try {
                        $cursor = Cursor::fromEncoded($value);

                        if ($cursor === null) {
                            $fail('The cursor is invalid.');

                            return;
                        }

                        $data = $cursor->toArray();
                        $id = $data['id'] ?? null;

                        if (
                            (! is_int($id) && ! is_string($id))
                            || filter_var(
                                $id,
                                FILTER_VALIDATE_INT,
                                ['options' => ['min_range' => 1]],
                            ) === false
                            || ! is_bool($data['_pointsToNextItems'] ?? null)
                            || count($data) !== 2
                        ) {
                            $fail('The cursor is invalid.');
                        }
                    } catch (\Throwable) {
                        $fail('The cursor is invalid.');
                    }
                },
            ],
        ];
    }
}
