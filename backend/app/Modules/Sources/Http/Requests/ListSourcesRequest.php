<?php

namespace App\Modules\Sources\Http\Requests;

use App\Modules\Sources\Enums\SourceType;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

/**
 * Filtres de la liste des sources (tous facultatifs).
 */
class ListSourcesRequest extends FormRequest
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
            'type' => ['sometimes', Rule::enum(SourceType::class)],
            'is_active' => ['sometimes', 'boolean'],
        ];
    }

    /**
     * Filtres valides, prets pour la requete.
     *
     * @return array{type?: SourceType, is_active?: bool}
     */
    public function filters(): array
    {
        $filters = [];

        if ($this->has('type')) {
            $filters['type'] = SourceType::from((string) $this->validated('type'));
        }

        if ($this->has('is_active')) {
            $filters['is_active'] = $this->boolean('is_active');
        }

        return $filters;
    }
}
