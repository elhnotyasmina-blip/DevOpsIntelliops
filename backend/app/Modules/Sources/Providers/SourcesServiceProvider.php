<?php

namespace App\Modules\Sources\Providers;

use App\Modules\Sources\Contracts\EventCatalog;
use App\Modules\Sources\Contracts\EventDashboardReader;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Metrics\EventMetrics;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Sources\Policies\EventPolicy;
use App\Modules\Sources\Policies\SourcePolicy;
use App\Modules\Sources\Services\EloquentEventCatalog;
use App\Modules\Sources\Services\EloquentEventDashboardReader;
use App\Shared\Support\ModuleServiceProvider;

class SourcesServiceProvider extends ModuleServiceProvider
{
    protected function policies(): array
    {
        return [
            Source::class => SourcePolicy::class,
            Event::class => EventPolicy::class,
        ];
    }

    protected function publicEnums(): array
    {
        return [
            'source_types' => SourceType::class,
        ];
    }

    protected function metricsCollectors(): array
    {
        return [EventMetrics::class];
    }

    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
        $this->app->bind(
            EventDashboardReader::class,
            EloquentEventDashboardReader::class,
        );
        $this->app->bind(
            EventCatalog::class,
            EloquentEventCatalog::class,
        );
    }
}
