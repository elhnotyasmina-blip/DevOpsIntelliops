<?php

namespace App\Modules\Sources\Providers;

use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Sources\Policies\EventPolicy;
use App\Modules\Sources\Policies\SourcePolicy;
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

    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
    }
}
