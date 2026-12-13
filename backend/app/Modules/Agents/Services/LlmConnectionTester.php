<?php

namespace App\Modules\Agents\Services;

use App\Modules\Agents\Enums\ServiceStatus;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Throwable;

/**
 * Bouton "Tester la connexion" de Parametres > IA : le LLM repond-il, et en combien de temps ?
 *
 * L'adresse vient UNIQUEMENT de la configuration du deploiement (LLM_BASE_URL) : l'ecran
 * n'envoie aucune adresse, le backend ne peut donc pas etre pousse a appeler un autre
 * serveur (SSRF). Appel d'une route sans effet, sans cle, sans redirection, delai court.
 */
class LlmConnectionTester
{
    /**
     * @return array{status: ServiceStatus, latency_ms: ?int}
     */
    public function test(): array
    {
        $baseUrl = (string) config('services.llm.base_url');

        if ($baseUrl === '') {
            return ['status' => ServiceStatus::Offline, 'latency_ms' => null];
        }

        $start = hrtime(true);

        try {
            $response = Http::withoutRedirecting()
                ->timeout((int) config('services.llm.timeout'))
                ->get(rtrim($baseUrl, '/').config('services.llm.health_path'));
        } catch (Throwable $exception) {
            Log::warning('LLM injoignable (test de connexion)', ['error' => $exception->getMessage()]);

            return ['status' => ServiceStatus::Offline, 'latency_ms' => null];
        }

        $latencyMs = (int) round((hrtime(true) - $start) / 1_000_000);

        return $response->successful()
            ? ['status' => ServiceStatus::Online, 'latency_ms' => $latencyMs]
            : ['status' => ServiceStatus::Offline, 'latency_ms' => null];
    }
}
