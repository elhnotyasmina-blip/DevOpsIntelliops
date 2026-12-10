<?php

use App\Modules\Agents\Http\Controllers\Internal\LlmSettingController;
use Illuminate\Support\Facades\Route;

// Routes internes du module Agents — servies sous /api/v1/internal (conteneur backend-internal)
// Agent 2 : fournisseur du LLM choisi par l'administrateur, lu avant chaque analyse
Route::get('settings/llm', [LlmSettingController::class, 'show'])
    ->middleware('agent.jwt:settings:read')
    ->name('internal.settings.llm');
