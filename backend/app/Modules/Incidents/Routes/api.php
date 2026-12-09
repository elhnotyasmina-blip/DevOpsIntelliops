<?php

use App\Modules\Incidents\Http\Controllers\Api\ApprovalController;
use App\Modules\Incidents\Models\Approval;
use Illuminate\Support\Facades\Route;

// API du module Incidents — servie sous /api/v1/incidents
Route::prefix('incidents')->name('incidents.')->group(function (): void {
    //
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
