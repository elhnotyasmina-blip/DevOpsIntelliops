<?php

use App\Modules\Sources\Http\Controllers\Api\SourceController;
use App\Modules\Sources\Models\Source;
use Illuminate\Support\Facades\Route;

// API du module Sources — servie sous /api/v1/sources
// Parametres > Sources : lecture pour tout utilisateur avec un role, gestion par
// l'administrateur (SourcePolicy).
Route::prefix('sources')
    ->name('sources.')
    ->middleware(['auth:sanctum', 'user.active'])
    ->group(function (): void {
        Route::get('/', [SourceController::class, 'index'])
            ->can('viewAny', Source::class)
            ->name('index');

        Route::post('/', [SourceController::class, 'store'])
            ->can('create', Source::class)
            ->name('store');

        Route::get('{source}', [SourceController::class, 'show'])
            ->whereNumber('source')
            ->can('view', 'source')
            ->name('show');

        Route::patch('{source}', [SourceController::class, 'update'])
            ->whereNumber('source')
            ->can('update', 'source')
            ->name('update');

        Route::delete('{source}', [SourceController::class, 'destroy'])
            ->whereNumber('source')
            ->can('delete', 'source')
            ->name('destroy');
    });
