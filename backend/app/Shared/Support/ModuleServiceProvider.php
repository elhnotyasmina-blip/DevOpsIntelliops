<?php

namespace App\Shared\Support;

use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\Route;
use Illuminate\Support\ServiceProvider;
use ReflectionClass;

/**
 * Base des providers de module.
 *
 * Charge automatiquement, s'ils existent, depuis le dossier du module :
 *  - Database/Migrations/
 *  - Routes/api.php  (servi sous /api/v1, middleware "api")
 * et enregistre les autorisations (RBAC) declarees par le module :
 *  - policies() : regles d'acces par modele
 *  - gates()    : regles d'acces generales, nommees
 *
 * Un module surcharge register()/boot() pour ses bindings et listeners,
 * en appelant parent::boot().
 */
abstract class ModuleServiceProvider extends ServiceProvider
{
    public function boot(): void
    {
        $path = $this->modulePath();

        if (is_dir($path.'/Database/Migrations')) {
            $this->loadMigrationsFrom($path.'/Database/Migrations');
        }

        if (is_file($path.'/Routes/api.php') && ! $this->app->routesAreCached()) {
            Route::middleware('api')
                ->prefix('api/v1')
                ->group($path.'/Routes/api.php');
        }

        foreach ($this->policies() as $model => $policy) {
            Gate::policy($model, $policy);
        }

        foreach ($this->gates() as $ability => $callback) {
            Gate::define($ability, $callback);
        }
    }

    /**
     * Policies du module : modele => policy.
     *
     * @return array<class-string, class-string>
     */
    protected function policies(): array
    {
        return [];
    }

    /**
     * Gates du module : nom de la regle => fonction qui recoit l'utilisateur connecte.
     *
     * @return array<string, callable>
     */
    protected function gates(): array
    {
        return [];
    }

    /**
     * Dossier racine du module (app/Modules/{Module}), déduit de l'emplacement
     * du provider concret (app/Modules/{Module}/Providers/...).
     */
    protected function modulePath(): string
    {
        return dirname((string) (new ReflectionClass(static::class))->getFileName(), 2);
    }
}
