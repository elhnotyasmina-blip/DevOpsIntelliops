<?php

namespace App\Providers;

use App\Shared\Audit\AuditChain;
use App\Shared\Audit\AuditTrail;
use App\Shared\Audit\DatabaseAuditTrail;
use App\Shared\Audit\PostgresAuditChain;
use App\Shared\Console\VerifyAuditChainCommand;
use App\Shared\Enums\Severity;
use App\Shared\Http\Controllers\Api\HttpMetricsController;
use App\Shared\Metrics\Http\ApcuHttpMetricsStore;
use App\Shared\Metrics\Http\HttpMetricsCollector;
use App\Shared\Metrics\Http\HttpMetricsStore;
use App\Shared\Metrics\MetricsRegistry;
use App\Shared\Security\AgentAuthenticator;
use App\Shared\Security\DenyAllAgentAuthenticator;
use App\Shared\Security\KeycloakAgentAuthenticator;
use App\Shared\Support\PublicEnums;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Http\Middleware\TrustProxies;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Facades\Route;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    /**
     * Register any application services.
     */
    public function register(): void
    {
        // Journal d'audit non modifiable (schema PostgreSQL "audit") ; remplace dans les tests PHP
        $this->app->singleton(AuditTrail::class, DatabaseAuditTrail::class);
        $this->app->singleton(AuditChain::class, PostgresAuditChain::class);

        // Qui est reconnu sur les routes internes : les agents munis d'un JWT Keycloak valide.
        // Sans emetteur Keycloak configure (conteneur public, oubli), personne : ferme par defaut.
        $this->app->bind(AgentAuthenticator::class, fn ($app) => filled(config('services.keycloak.issuer'))
            ? $app->make(KeycloakAgentAuthenticator::class)
            : new DenyAllAgentAuthenticator);

        // Listes de valeurs fixes publiees au frontend (GET /api/v1/meta/enums), remplies par les modules
        $this->app->singleton(PublicEnums::class);

        // Mesures metier lues par Prometheus (GET /api/v1/internal/metrics), declarees par les modules
        $this->app->singleton(MetricsRegistry::class);

        // Compteurs des requetes HTTP, partages par les processus Apache du conteneur (APCu)
        $this->app->singleton(HttpMetricsStore::class, ApcuHttpMetricsStore::class);

        // Conteneur backend-internal : aucun navigateur ne peut le joindre,
        // la route de Sanctum (/sanctum/csrf-cookie, connexion des utilisateurs) n'y sert a rien
        if (config('app.internal_api')) {
            config(['sanctum.routes' => false]);
        }
    }

    /**
     * Bootstrap any application services.
     */
    public function boot(): void
    {
        // En dev et en test, les pieges d'Eloquent deviennent des erreurs visibles :
        // requetes N+1 (relation chargee dans une boucle) et champs ignores (hors Fillable)
        Model::preventLazyLoading(! $this->app->isProduction());
        Model::preventSilentlyDiscardingAttributes(! $this->app->isProduction());

        if ($this->app->runningInConsole()) {
            $this->commands([VerifyAuditChainCommand::class]);
        }

        // Vraie IP de l'utilisateur derriere le frontend (config app.trusted_proxies).
        // Seulement X-Forwarded-For et -Proto : nginx ne fixe pas X-Forwarded-Host, une valeur
        // envoyee par le client serait crue. Aucun proxy de confiance pour backend-internal.
        TrustProxies::at(config('app.internal_api') ? [] : config('app.trusted_proxies'));
        TrustProxies::withHeaders(Request::HEADER_X_FORWARDED_FOR | Request::HEADER_X_FORWARDED_PROTO);

        // Routes internes des agents : protege contre une rafale d'evenements
        RateLimiter::for('agents', fn (Request $request) => Limit::perMinute(600)->by($request->ip()));

        // Requetes HTTP de ce conteneur : avec les mesures metier sur backend-internal
        $this->app->make(MetricsRegistry::class)->register(HttpMetricsCollector::class);

        // Gravite : vocabulaire commun (evenements, incidents)
        $this->app->make(PublicEnums::class)->register('severities', Severity::class);

        // Routes communes a toute l'application (app/Shared/Routes/api.php), comme celles des
        // modules : seulement sur le conteneur public, jamais sur backend-internal
        if (! config('app.internal_api') && ! $this->app->routesAreCached()) {
            Route::middleware('api')
                ->prefix('api/v1')
                ->group(app_path('Shared/Routes/api.php'));
        }

        // Backend public : ses requetes HTTP pour Prometheus, sur la porte dediee 9102 seulement
        // (Apache, docker/apache.conf) et avec le jeton Keycloak de Prometheus. Sans "api" :
        // ni session ni cookie. Jamais servi sur le port 8080 (metrics.port : 404).
        if (! config('app.internal_api') && ! $this->app->routesAreCached()) {
            Route::middleware(['metrics.port', 'agent.jwt:metrics:read', 'throttle:agents'])
                ->get('metrics', HttpMetricsController::class)
                ->name('metrics.http');
        }

        // Routes internes communes (app/Shared/Routes/internal.php) : seulement sur backend-internal,
        // avec la meme protection que les routes internes des modules (ModuleServiceProvider)
        if (config('app.internal_api') && ! $this->app->routesAreCached()) {
            Route::middleware(['api', 'agent.jwt', 'throttle:agents'])
                ->prefix('api/v1/internal')
                ->group(app_path('Shared/Routes/internal.php'));
        }
    }
}
