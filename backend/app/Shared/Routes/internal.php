<?php

use App\Shared\Http\Controllers\Api\MetricsController;
use Illuminate\Support\Facades\Route;

// Routes internes communes — servies sous /api/v1/internal sur le conteneur backend-internal
// seulement, avec l'authentification des agents (AppServiceProvider)

// Mesures metier lues par Prometheus (client Keycloak intelliops-prometheus)
Route::get('metrics', MetricsController::class)
    ->middleware('agent.jwt:metrics:read')
    ->name('internal.metrics');
