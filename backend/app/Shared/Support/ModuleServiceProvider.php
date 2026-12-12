<?php

namespace App\Shared\Support;

use App\Shared\Metrics\MetricsCollector;
use App\Shared\Metrics\MetricsRegistry;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\Route;
use Illuminate\Support\ServiceProvider;
use ReflectionClass;

/**
 * Base des providers de module.
 *
 * Charge automatiquement, s'ils existent, depuis le dossier du module :
 *  - Database/Migrations/
 *  - Routes/api.php       (servi sous /api/v1, middleware "api") : conteneur "backend"
 *  - Routes/internal.php  (servi sous /api/v1/internal, agents authentifies) : conteneur
 *    "backend-internal" (config app.internal_api)
 * et enregistre ce que le module declare :
 *  - policies()    : regles d'acces par modele (RBAC)
 *  - gates()       : regles d'acces generales, nommees (RBAC)
 *  - publicEnums() : listes de valeurs fixes publiees au frontend (GET /api/v1/meta/enums)
 *  - metricsCollectors() : mesures metier lues par Prometheus (GET /api/v1/internal/metrics)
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

        if (! $this->app->routesAreCached()) {
            $this->loadModuleRoutes($path);
        }

        foreach ($this->policies() as $model => $policy) {
            Gate::policy($model, $policy);
        }

        foreach ($this->gates() as $ability => $callback) {
            Gate::define($ability, $callback);
        }

        $publicEnums = $this->app->make(PublicEnums::class);
        foreach ($this->publicEnums() as $name => $enum) {
            $publicEnums->register($name, $enum);
        }

        $metrics = $this->app->make(MetricsRegistry::class);
        foreach ($this->metricsCollectors() as $collector) {
            $metrics->register($collector);
        }
    }

    /**
     * Un conteneur sert SOIT les routes publiques, SOIT les routes internes, jamais les deux
     * (config app.internal_api). Les routes internes recoivent toutes, ici et une seule fois,
     * l'authentification des agents : une route interne ne peut pas etre oubliee sans protection.
     */
    private function loadModuleRoutes(string $path): void
    {
        if (config('app.internal_api')) {
            if (is_file($path.'/Routes/internal.php')) {
                Route::middleware(['api', 'agent.jwt', 'throttle:agents'])
                    ->prefix('api/v1/internal')
                    ->group($path.'/Routes/internal.php');
            }

            return;
        }

        if (is_file($path.'/Routes/api.php')) {
            Route::middleware('api')
                ->prefix('api/v1')
                ->group($path.'/Routes/api.php');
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
     * Listes de valeurs fixes du module publiees au frontend (GET /api/v1/meta/enums) :
     * nom de la liste => enum. Voir PublicEnums.
     *
     * @return array<string, class-string<\BackedEnum>>
     */
    protected function publicEnums(): array
    {
        return [];
    }

    /**
     * Fournisseurs de mesures metier du module (comptages, sans donnee personnelle).
     * Voir MetricsCollector.
     *
     * @return list<class-string<MetricsCollector>>
     */
    protected function metricsCollectors(): array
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
