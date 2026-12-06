<?php

use App\Modules\Users\Http\Controllers\Api\AuthController;
use App\Modules\Users\Http\Controllers\Api\ProfileController;
use App\Modules\Users\Http\Controllers\Api\UserActivityController;
use App\Modules\Users\Http\Controllers\Api\UserController;
use App\Modules\Users\Http\Controllers\Api\UserExportController;
use App\Modules\Users\Http\Controllers\Api\UserInvitationController;
use App\Modules\Users\Http\Controllers\Api\UserPasswordResetController;
use App\Modules\Users\Http\Controllers\Api\UserStatusController;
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

    Route::post('activate', [UserInvitationController::class, 'activate'])
        ->middleware('throttle:5,1')
        ->name('activate');

    Route::middleware(['auth:sanctum', 'user.active'])->group(function (): void {

        // Authentification et profil personnel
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

        // Gestion administrative des utilisateurs — ADMIN uniquement
        Route::middleware('can:viewAny,'.User::class)->group(function (): void {

            Route::get('/', [UserController::class, 'index'])
                ->name('index');

            Route::get('export', [UserExportController::class, 'index'])
                ->middleware('throttle:10,1')
                ->name('export');

            Route::post('/', [UserInvitationController::class, 'store'])
                ->name('store');

            Route::get('{user}', [UserController::class, 'show'])
                ->whereNumber('user')
                ->name('show');
            Route::patch('{user}', [UserController::class, 'update'])
                ->whereNumber('user')
                ->name('update');
            Route::post('{user}/resend-invitation', [UserInvitationController::class, 'resend'])
                ->whereNumber('user')
                ->middleware('throttle:5,1')
                ->name('resend-invitation');

            Route::post('{user}/cancel-invitation', [UserInvitationController::class, 'cancel'])
                ->whereNumber('user')
                ->name('cancel-invitation');
            Route::post('{user}/deactivate', [UserStatusController::class, 'deactivate'])
                ->whereNumber('user')
                ->name('deactivate');

            Route::post('{user}/reactivate', [UserStatusController::class, 'reactivate'])
                ->whereNumber('user')
                ->middleware('throttle:5,1')
                ->name('reactivate');

            Route::post('{user}/send-password-reset', [UserPasswordResetController::class, 'store'])
                ->whereNumber('user')
                ->middleware('throttle:5,1')
                ->name('send-password-reset');

            Route::get('{user}/activity', [UserActivityController::class, 'show'])
                ->whereNumber('user')
                ->name('activity');

        });

    });
});
