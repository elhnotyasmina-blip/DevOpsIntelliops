<?php

use App\Modules\Agents\Http\Controllers\Api\AiSettingsController;
use Illuminate\Support\Facades\Route;

// API du module Agents — servie sous /api/v1/settings
// Parametres > IA : lecture seule, sauf le fournisseur du LLM (administrateur, mot de passe redemande).
Route::prefix('settings')
    ->name('settings.')
    ->middleware(['auth:sanctum', 'user.active'])
    ->group(function (): void {
        // Tout utilisateur avec un role
        Route::get('ai', [AiSettingsController::class, 'show'])
            ->can('view-ai-settings')
            ->name('ai.show');

        // Administrateur : ou partent les analyses (Ollama ou OpenAI). Mot de passe redemande,
        // donc limite comme le changement de mot de passe (5 par minute)
        Route::put('ai/llm-provider', [AiSettingsController::class, 'updateLlmProvider'])
            ->can('manage-ai-settings')
            ->middleware('throttle:5,1')
            ->name('ai.llm-provider.update');

        // Administrateur : appelle le LLM, donc limite (5 par minute)
        Route::post('llm/test', [AiSettingsController::class, 'testLlm'])
            ->can('manage-ai-settings')
            ->middleware('throttle:5,1')
            ->name('llm.test');
    });
