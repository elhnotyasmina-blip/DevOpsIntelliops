<?php

namespace App\Modules\Agents\Http\Controllers\Api;

use App\Modules\Agents\Enums\LlmProvider;
use App\Modules\Agents\Enums\ServiceStatus;
use App\Modules\Agents\Http\Requests\UpdateLlmProviderRequest;
use App\Modules\Agents\Models\AiSetting;
use App\Modules\Agents\Services\AgentsStatusReader;
use App\Modules\Agents\Services\LlmConnectionTester;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Validation\ValidationException;

/**
 * Parametres > IA.
 *
 * Un seul reglage choisi par l'administrateur : le FOURNISSEUR du LLM (Ollama ou OpenAI),
 * c'est-a-dire ou partent les analyses. Tout le reste est en lecture seule
 * (decisions des 8 et 9 decembre 2026) :
 *  - adresse, modele et cle du LLM : .env (famille 1, secrets et infrastructure) ;
 *  - seuils de l'IA : configuration des agents, changee par l'equipe IA par merge request (famille 2) ;
 *  - politiques verrouillees : code du backend (famille 2).
 */
class AiSettingsController extends Controller
{
    public function __construct(private readonly AuditTrail $audit) {}

    /**
     * Le choix de l'administrateur, et ce qui tourne reellement (demande aux agents a chaque
     * appel, aucune copie gardee).
     */
    public function show(AgentsStatusReader $reader): JsonResponse
    {
        ['status' => $status, 'report' => $report] = $reader->read();

        return response()->json([
            'data' => [
                'agents' => [
                    'status' => $status->value,
                    'version' => $report['version'] ?? null,
                ],
                'llm' => [
                    // Choisi par l'administrateur (seul champ modifiable de la page)
                    'selected_provider' => AiSetting::currentProvider()->value,
                    // Annonces par les agents : ce qu'ils utilisent, et les fournisseurs prets
                    'provider' => $report['llm']['provider'] ?? null,
                    'model' => $report['llm']['model'] ?? null,
                    'available_providers' => array_map(
                        fn (LlmProvider $provider) => $provider->value,
                        $report['available_providers'] ?? [],
                    ),
                ],
                'thresholds' => $report['thresholds'] ?? [
                    'confidence' => null,
                    'similarity' => null,
                    'dedup_window_minutes' => null,
                ],
                'policies' => [
                    // Une approbation sans reponse expire : l'action n'est pas executee (config/incidents.php)
                    'approval_ttl_minutes' => (int) config('incidents.approval_ttl_minutes'),
                    // Les secrets sont masques dans le journal d'audit (AuditRecord::MASK)
                    'audit_secrets_masked' => true,
                ],
                'checked_at' => now()->utc()->toIso8601ZuluString(),
            ],
        ]);
    }

    /**
     * L'administrateur choisit ou partent les analyses. Controle, car choisir OpenAI envoie
     * les logs sur Internet :
     *  - mot de passe redemande : une session volee ne suffit pas (chaque echec est trace) ;
     *  - liste fermee, aucune adresse saisie ;
     *  - un fournisseur autre qu'Ollama doit etre annonce pret par les agents, sinon 409
     *    (toutes les analyses echoueraient). Revenir a Ollama est toujours possible ;
     *  - le changement est trace, avant et apres, dans la meme transaction.
     */
    public function updateLlmProvider(UpdateLlmProviderRequest $request, AgentsStatusReader $reader): JsonResponse
    {
        $user = $request->user();
        abort_if($user === null, 401);

        if (! Hash::check((string) $request->validated('current_password'), $user->getAuthPassword())) {
            $this->audit->record(AuditRecord::user($user->getAuthIdentifier(), AuditAction::LlmProviderChangeFailed,
                $request, AuditSubject::AiSettings, AiSetting::SINGLE_ID, ['reason' => 'CURRENT_PASSWORD_INCORRECT']));

            throw ValidationException::withMessages([
                'current_password' => 'The current password is incorrect.',
            ]);
        }

        $provider = $request->provider();

        if ($provider !== LlmProvider::Ollama) {
            ['status' => $status, 'report' => $report] = $reader->read();

            if ($status !== ServiceStatus::Online || ! in_array($provider, $report['available_providers'] ?? [], true)) {
                $this->audit->record(AuditRecord::user($user->getAuthIdentifier(), AuditAction::LlmProviderChangeFailed,
                    $request, AuditSubject::AiSettings, AiSetting::SINGLE_ID,
                    ['reason' => 'PROVIDER_NOT_AVAILABLE', 'llm_provider' => $provider->value, 'agents_status' => $status->value]));

                return response()->json([
                    'message' => 'This provider is not configured in the agents: analyses would fail.',
                ], 409);
            }
        }

        $setting = DB::transaction(function () use ($provider, $user, $request): AiSetting {
            $setting = AiSetting::query()->lockForUpdate()->find(AiSetting::SINGLE_ID)
                ?? new AiSetting(['llm_provider' => LlmProvider::Ollama]);

            $before = $setting->exists ? $setting->llm_provider : null;

            if ($before === $provider) {
                return $setting;
            }

            $setting->id = AiSetting::SINGLE_ID;
            $setting->fill(['llm_provider' => $provider, 'updated_by' => $user->getAuthIdentifier()])->save();

            $this->audit->record(AuditRecord::user($user->getAuthIdentifier(), AuditAction::LlmProviderChanged,
                $request, AuditSubject::AiSettings, AiSetting::SINGLE_ID, [
                    'before' => ['llm_provider' => $before?->value],
                    'after' => ['llm_provider' => $provider->value],
                ]));

            return $setting;
        });

        return response()->json([
            'data' => [
                'llm_provider' => $setting->llm_provider->value,
                'updated_at' => $setting->updated_at?->utc()->toIso8601ZuluString(),
            ],
        ]);
    }

    /**
     * Le LLM configure repond-il ? Corps vide : aucune adresse acceptee de l'ecran.
     */
    public function testLlm(Request $request, LlmConnectionTester $tester): JsonResponse
    {
        ['status' => $status, 'latency_ms' => $latencyMs] = $tester->test();

        $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(), AuditAction::LlmConnectionTested,
            $request, details: ['status' => $status->value, 'latency_ms' => $latencyMs]));

        return response()->json([
            'data' => [
                'status' => $status->value,
                'latency_ms' => $latencyMs,
                'checked_at' => now()->utc()->toIso8601ZuluString(),
            ],
        ]);
    }
}
