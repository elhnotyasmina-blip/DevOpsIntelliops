<?php

use App\Shared\Http\Controllers\Api\MetaController;
use Illuminate\Support\Facades\Route;

// Routes communes a toute l'application — servies sous /api/v1 (AppServiceProvider)
Route::prefix('meta')
    ->name('meta.')
    ->middleware('auth:sanctum')
    ->group(function (): void {
        Route::get('enums', [MetaController::class, 'enums'])
            ->name('enums');
    });
