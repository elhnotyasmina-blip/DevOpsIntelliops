<?php

namespace Tests\Fixtures\InternalApiModule;

use App\Shared\Support\ModuleServiceProvider;

/**
 * Module factice pour tester le chargement des routes par ModuleServiceProvider :
 * une route publique (Routes/api.php) et une route interne (Routes/internal.php).
 */
class FixtureModuleServiceProvider extends ModuleServiceProvider
{
    protected function modulePath(): string
    {
        return __DIR__;
    }
}
