<?php

namespace App\Shared\Http\Controllers\Api;

use App\Shared\Http\Controllers\Controller;
use App\Shared\Support\PublicEnums;
use Illuminate\Http\JsonResponse;

/**
 * Informations communes dont le frontend a besoin pour construire ses ecrans.
 */
class MetaController extends Controller
{
    /**
     * Listes officielles des valeurs fixes (roles, types d'incident, gravites, canaux,
     * types de source) : les menus deroulants du frontend sont remplis avec, jamais en dur.
     */
    public function enums(PublicEnums $enums): JsonResponse
    {
        return response()->json(['data' => $enums->toArray()]);
    }
}
