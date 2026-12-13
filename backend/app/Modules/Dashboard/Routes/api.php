<?php

use App\Modules\Dashboard\Http\Controllers\Api\DashboardController;
use Illuminate\Support\Facades\Route;

Route::prefix('dashboard')
    ->name('dashboard.')
    ->middleware(['auth:sanctum', 'user.active'])
    ->group(function (): void {
        Route::get('/', [DashboardController::class, 'show'])
            ->can('view-dashboard')
            ->name('show');

        Route::get('health', [DashboardController::class, 'health'])
            ->can('view-dashboard-health')
            ->name('health');
    });
