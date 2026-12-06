<?php

namespace App\Modules\Audit\Http\Requests;

use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditSubject;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

/**
 * Filtres de la liste du journal d'audit. Tous facultatifs.
 * L'acces (administrateur) est verifie par la route (can:view-audit).
 */
class ListAuditLogsRequest extends FormRequest
{
    /** Filtres de recherche (tous les champs sauf la pagination) */
    public const FILTERS = ['from', 'to', 'action', 'actor_type', 'actor_id', 'subject_type', 'subject_id', 'trace_id'];

    public const DEFAULT_PER_PAGE = 50;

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
            'from' => ['nullable', 'date'],
            'to' => ['nullable', 'date', 'after_or_equal:from'],
            'action' => ['nullable', Rule::enum(AuditAction::class)],
            'actor_type' => ['nullable', Rule::enum(ActorType::class)],
            'actor_id' => ['nullable', 'string', 'max:100'],
            'subject_type' => ['nullable', Rule::enum(AuditSubject::class)],
            'subject_id' => ['nullable', 'string', 'max:50'],
            'trace_id' => ['nullable', 'string', 'max:100'],
            'per_page' => ['nullable', 'integer', 'min:1', 'max:100'],
            'cursor' => ['nullable', 'string', 'max:500'],
        ];
    }

    /**
     * Filtres renseignes, sans la pagination.
     *
     * @return array<string, string>
     */
    public function filters(): array
    {
        /** @var array<string, string> */
        return array_filter(
            $this->safe()->only(self::FILTERS),
            fn (mixed $value): bool => $value !== null && $value !== '',
        );
    }

    public function perPage(): int
    {
        return (int) ($this->validated('per_page') ?? self::DEFAULT_PER_PAGE);
    }

    /**
     * Premiere page d'une recherche (pas de curseur) : c'est elle qui est tracee.
     */
    public function isNewSearch(): bool
    {
        return blank($this->validated('cursor'));
    }
}
