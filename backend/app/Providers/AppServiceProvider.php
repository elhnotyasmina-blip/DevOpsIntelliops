<?php

namespace App\Providers;

use App\Shared\Security\AgentAuthenticator;
use App\Shared\Security\DenyAllAgentAuthenticator;
use App\Shared\Security\KeycloakAgentAuthenticator;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    /**
     * Register any application services.
     */
    public function register(): void
    {
        // Qui est reconnu sur les routes internes : les agents munis d'un JWT Keycloak valide.
        // Sans emetteur Keycloak configure (conteneur public, oubli), personne : ferme par defaut.
        $this->app->bind(AgentAuthenticator::class, fn ($app) => filled(config('services.keycloak.issuer'))
            ? $app->make(KeycloakAgentAuthenticator::class)
            : new DenyAllAgentAuthenticator);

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

        // Routes internes des agents : protege contre une rafale d'evenements
        RateLimiter::for('agents', fn (Request $request) => Limit::perMinute(600)->by($request->ip()));
    }
}
