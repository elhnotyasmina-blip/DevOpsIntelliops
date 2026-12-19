<?php

use App\Modules\Incidents\Http\Controllers\Api\ApprovalController;
use App\Modules\Incidents\Http\Controllers\Api\IncidentController;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use Illuminate\Support\Facades\Route;

// API du module Incidents — servie sous /api/v1/incidents
// Liste filtree par espace (visibleTo) ; le statut est change par un humain uniquement.
Route::prefix('incidents')
    ->name('incidents.')
    ->middleware(['auth:sanctum', 'user.active', 'can:viewAny,'.Incident::class])
    ->group(function (): void {
        Route::get('/', [IncidentController::class, 'index'])->name('index');

        // Compteurs du bandeau et des onglets
        Route::get('summary', [IncidentController::class, 'summary'])->name('summary');

        Route::get('{incident}', [IncidentController::class, 'show'])
            ->whereNumber('incident')
            ->name('show');

        // Chronologie du traitement (6 etapes)
        Route::get('{incident}/timeline', [IncidentController::class, 'timeline'])
            ->whereNumber('incident')
            ->name('timeline');

        Route::patch('{incident}/status', [IncidentController::class, 'changeStatus'])
            ->whereNumber('incident')
            ->name('status');
    });

// Consultation et decision des demandes de validation humaine.
Route::prefix('approvals')
    ->name('approvals.')
    ->middleware(['auth:sanctum', 'user.active'])
    ->group(function (): void {
        Route::get('/', [ApprovalController::class, 'index'])
            ->can('viewAny', Approval::class)
            ->name('index');

        Route::get('{approval}', [ApprovalController::class, 'show'])
            ->whereNumber('approval')
            ->can('viewAny', Approval::class)
            ->name('show');

        Route::post('{approval}/decide', [ApprovalController::class, 'decide'])
            ->whereNumber('approval')
            ->can('viewAny', Approval::class)
            ->name('decide');
    });
