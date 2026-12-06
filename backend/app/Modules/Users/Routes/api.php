<?php

use App\Modules\Users\Http\Controllers\Api\AuthController;
use App\Modules\Users\Http\Controllers\Api\ProfileController;
use Illuminate\Support\Facades\Route;

// API du module Users — servie sous /api/v1/users
Route::prefix('users')->name('users.')->group(function (): void {

    Route::post('login', [AuthController::class, 'login'])
        ->middleware('throttle:5,1')
        ->name('login');

    Route::post('forgot-password', [AuthController::class, 'forgotPassword'])
        ->middleware('throttle:3,1')
        ->name('forgot-password');
    Route::post('reset-password', [AuthController::class, 'resetPassword'])
        ->middleware('throttle:5,1')
        ->name('reset-password');

    Route::middleware('auth:sanctum')->group(function (): void {

        Route::post('logout', [AuthController::class, 'logout'])
            ->name('logout');

        Route::get('me', [AuthController::class, 'me'])
            ->name('me');

        // Parametres > Mon compte : chacun modifie uniquement son propre profil
        Route::patch('me', [ProfileController::class, 'update'])
            ->name('me.update');
        Route::put('me/password', [ProfileController::class, 'updatePassword'])
            ->middleware('throttle:5,1')
            ->name('me.password');

    });
});
