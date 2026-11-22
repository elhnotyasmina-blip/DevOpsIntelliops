<?php

namespace App\Modules\Notifications\Providers;

use App\Shared\Support\ModuleServiceProvider;

class NotificationsServiceProvider extends ModuleServiceProvider
{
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
