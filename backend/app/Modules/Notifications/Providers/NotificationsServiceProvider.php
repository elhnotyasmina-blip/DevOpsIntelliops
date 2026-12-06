<?php

namespace App\Modules\Notifications\Providers;

use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Notifications\Models\NotificationRule;
use App\Modules\Notifications\Policies\NotificationLogPolicy;
use App\Modules\Notifications\Policies\NotificationRulePolicy;
use App\Shared\Support\ModuleServiceProvider;

class NotificationsServiceProvider extends ModuleServiceProvider
{
    protected function policies(): array
    {
        return [
            NotificationRule::class => NotificationRulePolicy::class,
            NotificationLog::class => NotificationLogPolicy::class,
        ];
    }

    protected function publicEnums(): array
    {
        return [
            'channels' => Channel::class,
        ];
    }

    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
    }

    public function boot(): void
    {
        parent::boot();

        // Abonnement aux événements publiés par les autres modules
        // (ex. IncidentsContracts\Events\...) :
        // Event::listen(IncidentOpened::class, SendIncidentAlert::class);
    }
}
