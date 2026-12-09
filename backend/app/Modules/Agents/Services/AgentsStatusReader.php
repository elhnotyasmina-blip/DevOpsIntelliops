<?php

namespace App\Modules\Agents\Services;

use App\Modules\Agents\Enums\LlmProvider;
use App\Modules\Agents\Enums\ServiceStatus;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Validator;
use Illuminate\Validation\Rule;
use Throwable;

/**
 * Demande aux agents leur configuration IA (modele, seuils) : GET {AGENTS_API_URL}/status.
 *
 * Les valeurs appartiennent a l'equipe IA (configuration des agents) : le backend les lit a
 * chaque affichage et n'en garde aucune copie, donc ce qui est affiche est ce qui tourne.
 * La reponse vient d'un autre service : elle est validee strictement, et seuls les champs
 * attendus sont gardes. Jamais de redirection suivie, delai court.
 */
class AgentsStatusReader
{
    /**
     * @return array{status: ServiceStatus, report: array{version: string, llm: array{provider: string, model: string}, available_providers: list<LlmProvider>, thresholds: array{confidence: ?float, similarity: ?float, dedup_window_minutes: ?int}}|null}
     */
    public function read(): array
    {
        $baseUrl = (string) config('services.agents.api_url');

        if ($baseUrl === '') {
            return $this->offline();
        }

        try {
            $response = Http::acceptJson()
                ->withoutRedirecting()
                ->timeout((int) config('services.agents.timeout'))
                ->get(rtrim($baseUrl, '/').config('services.agents.status_path'));
        } catch (Throwable $exception) {
            Log::warning('Agents injoignables (etat IA)', ['error' => $exception->getMessage()]);

            return $this->offline();
        }

        if (! $response->successful()) {
            return $this->offline();
        }

        $body = $response->json();
        $validator = Validator::make(is_array($body) ? $body : [], $this->rules());

        if ($validator->fails()) {
            // Seulement les noms des champs en defaut, jamais les valeurs recues
            Log::warning('Etat des agents non conforme au contrat', ['fields' => $validator->errors()->keys()]);

            return ['status' => ServiceStatus::Invalid, 'report' => null];
        }

        $data = $validator->validated();

        return [
            'status' => ServiceStatus::Online,
            'report' => [
                'version' => $data['version'],
                'llm' => [
                    'provider' => $data['llm']['provider'],
                    'model' => $data['llm']['model'],
                ],
                'available_providers' => array_map(
                    fn (string $provider) => LlmProvider::from($provider),
                    array_values(array_unique($data['available_providers'])),
                ),
                'thresholds' => [
                    'confidence' => $this->float($data['thresholds']['confidence']),
                    'similarity' => $this->float($data['thresholds']['similarity']),
                    'dedup_window_minutes' => $data['thresholds']['dedup_window_minutes'] === null
                        ? null : (int) $data['thresholds']['dedup_window_minutes'],
                ],
            ],
        ];
    }

    /**
     * @return array<string, list<mixed>>
     */
    private function rules(): array
    {
        return [
            'schema_version' => ['required', 'string', 'in:1.0'],
            'version' => ['required', 'string', 'max:50', 'regex:/^[A-Za-z0-9._+-]+$/'],
            'llm' => ['required', 'array'],
            'llm.provider' => ['required', 'string', 'max:50', 'regex:/^[A-Za-z0-9._-]+$/'],
            'llm.model' => ['required', 'string', 'max:100', 'regex:/^[A-Za-z0-9._:\/-]+$/'],
            // Fournisseurs prets dans les agents (OPENAI : cle presente dans leur .env)
            'available_providers' => ['present', 'array', 'max:2'],
            'available_providers.*' => ['string', Rule::enum(LlmProvider::class)],
            'thresholds' => ['required', 'array'],
            // null : le seuil n'existe pas (encore) dans les agents
            'thresholds.confidence' => ['present', 'nullable', 'numeric', 'between:0,1'],
            'thresholds.similarity' => ['present', 'nullable', 'numeric', 'between:0,1'],
            'thresholds.dedup_window_minutes' => ['present', 'nullable', 'integer', 'between:1,1440'],
        ];
    }

    private function float(mixed $value): ?float
    {
        return $value === null ? null : (float) $value;
    }

    /**
     * @return array{status: ServiceStatus, report: null}
     */
    private function offline(): array
    {
        return ['status' => ServiceStatus::Offline, 'report' => null];
    }
}
