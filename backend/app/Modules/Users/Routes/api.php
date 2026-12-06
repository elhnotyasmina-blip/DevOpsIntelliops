<?php

use App\Modules\Users\Http\Controllers\Api\AuthController;
use App\Modules\Users\Http\Controllers\Api\UserController;
use App\Modules\Users\Models\User;
use Illuminate\Support\Facades\Route;

// API du module Users — servie sous /api/v1/users
Route::prefix('users')->name('users.')->group(function (): void {

    // Authentification publique
    Route::post('login', [AuthController::class, 'login'])
        ->middleware('throttle:5,1')
        ->name('login');

    Route::post('forgot-password', [AuthController::class, 'forgotPassword'])
        ->middleware('throttle:3,1')
        ->name('forgot-password');

    Route::post('reset-password', [AuthController::class, 'resetPassword'])
        ->middleware('throttle:5,1')
        ->name('reset-password');

    Route::middleware(['auth:sanctum', 'user.active'])->group(function (): void {

        // Authentification et profil personnel
        Route::post('logout', [AuthController::class, 'logout'])
            ->name('logout');

        Route::get('me', [AuthController::class, 'me'])
            ->name('me');

        // Gestion administrative des utilisateurs — ADMIN uniquement
        Route::middleware('can:viewAny,'.User::class)->group(function (): void {

            Route::get('/', [UserController::class, 'index'])
                ->name('index');

            Route::get('{user}', [UserController::class, 'show'])
                ->whereNumber('user')
                ->name('show');

        });

    });
});
