<?php

namespace App\Shared\Http\Middleware;

use App\Shared\Metrics\Http\HttpMetricsStore;
use Closure;
use Illuminate\Http\Request;
use Illuminate\Routing\Route;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

/**
 * Compte chaque requete HTTP (nombre, duree, famille du statut) : middleware global.
 *
 * Etiquettes bornees, sans donnee personnelle (decision B4) :
 *  - route  : NOM de la route (incidents.show), jamais l'adresse (/incidents/4521) ;
 *    adresse inconnue (404, robot qui essaie des adresses) : "aucune" ; route sans nom : "sans_nom" ;
 *  - method : GET, HEAD, POST, PUT, PATCH, DELETE, OPTIONS, sinon "OTHER" ;
 *  - status : 2xx, 3xx, 4xx, 5xx.
 * Jamais d'IP, d'utilisateur, de parametres ni de navigateur.
 *
 * Non comptees : /up (controle de sante de Docker, toutes les 30 s) et les routes des mesures
 * (Prometheus ne se compte pas lui-meme).
 */
class RecordHttpMetrics
{
    private const METHODS = ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'];

    private const IGNORED_ROUTES = ['internal.metrics', 'metrics.http'];

    public function __construct(private readonly HttpMetricsStore $store) {}

    public function handle(Request $request, Closure $next): Response
    {
        $start = hrtime(true);

        $response = $next($request);

        try {
            $this->record($request, $response, (hrtime(true) - $start) / 1e9);
        } catch (Throwable) {
            // Une mesure ratee ne doit jamais casser la reponse de l'utilisateur
        }

        return $response;
    }

    private function record(Request $request, Response $response, float $seconds): void
    {
        if ($request->is('up')) {
            return;
        }

        $route = $request->route();
        $name = $route instanceof Route ? ($route->getName() ?? 'sans_nom') : 'aucune';

        if (in_array($name, self::IGNORED_ROUTES, true)) {
            return;
        }

        $method = strtoupper($request->getMethod());

        $this->store->record(
            $name,
            in_array($method, self::METHODS, true) ? $method : 'OTHER',
            intdiv($response->getStatusCode(), 100).'xx',
            $seconds,
        );
    }
}
