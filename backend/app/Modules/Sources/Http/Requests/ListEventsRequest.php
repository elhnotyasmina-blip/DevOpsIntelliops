<?php

namespace App\Modules\Sources\Http\Requests;

use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\EventType;
use App\Modules\Sources\Enums\SourceStatus;
use App\Modules\Sources\Enums\SourceType;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

class ListEventsRequest extends FormRequest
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
            'search' => ['sometimes', 'required', 'string', 'max:255', 'not_regex:/\x00/'],
            'source_type' => ['sometimes', 'required', Rule::enum(SourceType::class)],
            'severity' => ['sometimes', 'required', Rule::enum(Severity::class)],
            'status' => ['sometimes', 'required', Rule::enum(EventStatus::class)],
            'source_status' => ['sometimes', 'required', Rule::enum(SourceStatus::class)],
            'event_type' => ['sometimes', 'required', Rule::enum(EventType::class)],
            'environment' => ['sometimes', 'required', Rule::enum(Environment::class)],
            'from' => ['sometimes', 'required', 'string', 'date_format:Y-m-d\TH:i:s\Z'],
            'to' => [
                'sometimes',
                'required',
                'string',
                'date_format:Y-m-d\TH:i:s\Z',
                Rule::when($this->has('from'), ['after_or_equal:from']),
            ],
            'sort_by' => ['sometimes', 'required', Rule::in(['occurred_at', 'collected_at', 'severity'])],
            'sort_direction' => ['sometimes', 'required', Rule::in(['asc', 'desc'])],
            'page' => ['sometimes', 'required', 'integer', 'min:1', 'max:2147483647'],
            'per_page' => ['sometimes', 'required', 'integer', Rule::in([10, 25, 50])],
        ];
    }
}
