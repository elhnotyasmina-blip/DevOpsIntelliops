<?php

namespace App\Modules\Sources\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;

class ShowEventRequest extends FormRequest
{
    public function authorize(): bool
    {
        return true;
    }

    protected function prepareForValidation(): void
    {
        $id = $this->route('event');

        abort_unless(
            is_string($id)
                && ctype_digit($id)
                && filter_var($id, FILTER_VALIDATE_INT, [
                    'options' => ['min_range' => 1],
                ]) !== false,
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

    public function eventId(): int
    {
        return (int) $this->route('event');
    }
}
