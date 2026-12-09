<?php

namespace App\Modules\Agents\Http\Controllers\Internal;

use App\Modules\Agents\Models\AiSetting;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;

/**
 * L'agent 2 demande, avant chaque analyse, a quel fournisseur l'envoyer (droit settings:read).
 *
 * Seulement le fournisseur choisi par l'administrateur : jamais d'adresse ni de cle (elles
 * restent dans le .env des agents). Lecture seule, non tracee. Si l'agent 2 ne peut pas lire
 * ce choix, il utilise Ollama : les donnees ne sortent pas (contrat d'echange, section 11).
 */
class LlmSettingController extends Controller
{
    public function show(): JsonResponse
    {
        $setting = AiSetting::current();

        return response()->json([
            'schema_version' => '1.0',
            'llm_provider' => AiSetting::currentProvider()->value,
            'updated_at' => $setting?->updated_at?->utc()->toIso8601ZuluString(),
        ]);
    }
}
