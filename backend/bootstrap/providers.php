<?php

use App\Modules\Agents\Providers\AgentsServiceProvider;
use App\Modules\Audit\Providers\AuditServiceProvider;
use App\Modules\Dashboard\Providers\DashboardServiceProvider;
use App\Modules\Incidents\Providers\IncidentsServiceProvider;
use App\Modules\Notifications\Providers\NotificationsServiceProvider;
use App\Modules\Sources\Providers\SourcesServiceProvider;
use App\Modules\Users\Providers\UsersServiceProvider;
use App\Providers\AppServiceProvider;

return [
    AppServiceProvider::class,

    // Modules métier
    UsersServiceProvider::class,
    SourcesServiceProvider::class,
    IncidentsServiceProvider::class,
    NotificationsServiceProvider::class,
    AuditServiceProvider::class,
    AgentsServiceProvider::class,
    DashboardServiceProvider::class,
];
