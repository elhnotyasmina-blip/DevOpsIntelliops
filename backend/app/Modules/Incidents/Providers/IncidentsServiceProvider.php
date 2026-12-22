<?php

namespace App\Modules\Incidents\Providers;

use App\Modules\Incidents\Contracts\ApprovalStatistics;
use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Contracts\IncidentDashboardReader;
use App\Modules\Incidents\Metrics\IncidentMetrics;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Incidents\Policies\ApprovalPolicy;
use App\Modules\Incidents\Policies\IncidentPolicy;
use App\Modules\Incidents\Services\EloquentApprovalStatistics;
use App\Modules\Incidents\Services\EloquentIncidentDashboardReader;
use App\Shared\Support\ModuleServiceProvider;

class IncidentsServiceProvider extends ModuleServiceProvider
{
    protected function policies(): array
    {
        return [
            Incident::class => IncidentPolicy::class,
            Approval::class => ApprovalPolicy::class,
        ];
    }

    protected function publicEnums(): array
    {
        return [
            'incident_types' => IncidentType::class,
        ];
    }

    protected function metricsCollectors(): array
    {
        return [IncidentMetrics::class];
    }

    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
        $this->app->bind(
            ApprovalStatistics::class,
            EloquentApprovalStatistics::class,
        );
        $this->app->bind(
            IncidentDashboardReader::class,
            EloquentIncidentDashboardReader::class,
        );
    }
}
