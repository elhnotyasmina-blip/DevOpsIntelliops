<?php

use App\Modules\Notifications\Http\Controllers\Api\NotificationRuleController;
use App\Modules\Notifications\Models\NotificationRule;
use Illuminate\Support\Facades\Route;

// API du module Notifications — servie sous /api/v1/notifications
Route::prefix('notifications')
    ->name('notifications.')
    ->middleware(['auth:sanctum', 'user.active'])
    ->group(function (): void {

        // Parametres > Regles de notification : lecture pour tout utilisateur avec un role,
        // gestion par l'administrateur (NotificationRulePolicy)
        Route::prefix('rules')->name('rules.')->group(function (): void {
            Route::get('/', [NotificationRuleController::class, 'index'])
                ->can('viewAny', NotificationRule::class)
                ->name('index');

            Route::post('/', [NotificationRuleController::class, 'store'])
                ->can('create', NotificationRule::class)
                ->name('store');

            Route::patch('{rule}', [NotificationRuleController::class, 'update'])
                ->whereNumber('rule')
                ->can('update', 'rule')
                ->name('update');

            Route::delete('{rule}', [NotificationRuleController::class, 'destroy'])
                ->whereNumber('rule')
                ->can('delete', 'rule')
                ->name('destroy');
        });
    });
