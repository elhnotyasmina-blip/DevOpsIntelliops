<?php

namespace App\Shared\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Porte des mesures du backend public (alias "metrics.port", decision B2) : 404 si la requete
 * n'est pas arrivee par le port 9102.
 *
 * C'est APACHE qui le dit (SetEnv INTELLIOPS_METRICS_PORT dans le site du port 9102,
 * docker/apache.conf), jamais la requete : l'en-tete Host ("backend:9102") et le port qu'en
 * deduit Laravel (getPort()) sont ecrits par le visiteur. Un en-tete envoye par le visiteur
 * arrive en HTTP_INTELLIOPS_METRICS_PORT, pas sous ce nom.
 */
class EnsureMetricsPort
{
    public const SERVER_VARIABLE = 'INTELLIOPS_METRICS_PORT';

    public function handle(Request $request, Closure $next): Response
    {
        if ($request->server->get(self::SERVER_VARIABLE) !== '1') {
            abort(Response::HTTP_NOT_FOUND);
        }

        return $next($request);
    }
}
