<?php

use App\Modules\Sources\Http\Controllers\Api\EventController;
use App\Modules\Sources\Http\Controllers\Api\SourceController;
use App\Modules\Sources\Models\Event;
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

// Consultation des evenements : espace administrateur (EventPolicy).
Route::prefix('events')
    ->name('events.')
    ->middleware(['auth:sanctum', 'user.active'])
    ->group(function (): void {
        Route::get('/', [EventController::class, 'index'])
            ->can('viewAny', Event::class)
            ->name('index');

        Route::get('{event}', [EventController::class, 'show'])
            ->whereNumber('event')
            ->can('view', Event::class)
            ->name('show');
    });
