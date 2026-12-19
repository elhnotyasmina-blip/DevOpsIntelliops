<?php

use App\Modules\Notifications\Http\Controllers\Api\NotificationController;
use App\Modules\Notifications\Models\NotificationLog;
use Illuminate\Support\Facades\Route;

// API du module Notifications, servie sous /api/v1/notifications.
// L'administrateur supervise tous les envois ; un membre du groupe IT lit ce qu'il a recu.
Route::prefix('notifications')
    ->name('notifications.')
    ->middleware(['auth:sanctum', 'user.active', 'can:viewAny,'.NotificationLog::class])
    ->group(function (): void {
        Route::get('/', [NotificationController::class, 'index'])
            ->name('index');

        Route::get('unread-count', [NotificationController::class, 'unreadCount'])
            ->name('unread-count');

        Route::post('read-all', [NotificationController::class, 'markAllAsRead'])
            ->name('read-all');

        Route::get('{notification}', [NotificationController::class, 'show'])
            ->whereNumber('notification')
            ->name('show');

        Route::post('{notification}/read', [NotificationController::class, 'markAsRead'])
            ->whereNumber('notification')
            ->name('read');
    });
