<?php

namespace App\Modules\Agents\Http\Requests;

use App\Modules\Agents\Enums\LlmProvider;
use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

/**
 * Choix du fournisseur du LLM par l'administrateur.
 * Le mot de passe est verifie dans le controleur, pour que chaque echec soit trace.
 */
class UpdateLlmProviderRequest extends FormRequest
{
    /**
     * @return array<string, list<mixed>>
     */
    public function rules(): array
    {
        return [
            'llm_provider' => ['required', 'string', Rule::enum(LlmProvider::class)],
            'current_password' => ['required', 'string', 'max:255'],
        ];
    }

    public function provider(): LlmProvider
    {
        return LlmProvider::from($this->validated('llm_provider'));
    }
}
