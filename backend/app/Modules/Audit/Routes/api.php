<?php

use App\Modules\Audit\Http\Controllers\Api\AuditLogController;
use Illuminate\Support\Facades\Route;

// API du module Audit — servie sous /api/v1/audit
// LECTURE SEULE, administrateur uniquement : aucune route POST, PUT, PATCH ni DELETE
// (verifie par AuditLogApiTest ; PostgreSQL refuse de toute facon toute modification).
// Les lignes sont ecrites uniquement par le code metier (App\Shared\Audit\AuditTrail).
Route::prefix('audit')
    ->name('audit.')
    ->middleware(['auth:sanctum', 'user.active', 'can:view-audit'])
    ->group(function (): void {
        Route::get('logs', [AuditLogController::class, 'index'])
            ->name('logs.index');

        // Consultations du journal par l'administrateur (AUDIT_VIEWED), a part des autres traces
        Route::get('access-logs', [AuditLogController::class, 'accessLogs'])
            ->name('access-logs.index');

        Route::get('logs/{id}', [AuditLogController::class, 'show'])
            ->whereNumber('id')
            ->name('logs.show');

        // Relit tout le journal : limite pour ne pas surcharger PostgreSQL
        Route::get('verify', [AuditLogController::class, 'verify'])
            ->middleware('throttle:10,1')
            ->name('verify');
    });
