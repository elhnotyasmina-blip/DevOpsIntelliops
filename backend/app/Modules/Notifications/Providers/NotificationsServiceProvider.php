<?php

namespace App\Modules\Notifications\Providers;

use App\Modules\Notifications\Contracts\IncidentNotificationHistory;
use App\Modules\Notifications\Contracts\NotificationDashboardReader;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Metrics\NotificationMetrics;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Notifications\Policies\NotificationLogPolicy;
use App\Modules\Notifications\Services\EloquentIncidentNotificationHistory;
use App\Modules\Notifications\Services\EloquentNotificationDashboardReader;
use App\Shared\Support\ModuleServiceProvider;

/**
 * Module Notifications : historique des envois de l'agent 3.
 *
 * L'agent 3 decide seul du canal et des destinataires (son routage, dans son code) : il n'y a
 * pas de regles de notification reglables par l'administrateur (retirees le 8 decembre 2026).
 */
class NotificationsServiceProvider extends ModuleServiceProvider
{
    protected function policies(): array
    {
        return [
            NotificationLog::class => NotificationLogPolicy::class,
        ];
    }

    protected function publicEnums(): array
    {
        return [
            'channels' => Channel::class,
        ];
    }

    protected function metricsCollectors(): array
    {
        return [NotificationMetrics::class];
    }

    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
        $this->app->bind(
            NotificationDashboardReader::class,
            EloquentNotificationDashboardReader::class,
        );
        $this->app->bind(
            IncidentNotificationHistory::class,
            EloquentIncidentNotificationHistory::class,
        );
    }

    public function boot(): void
    {
        parent::boot();

        // Abonnement aux événements publiés par les autres modules
        // (ex. IncidentsContracts\Events\...) :
        // Event::listen(IncidentOpened::class, SendIncidentAlert::class);
    }
}
