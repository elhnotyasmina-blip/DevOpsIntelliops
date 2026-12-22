<?php

namespace App\Shared\Http\Controllers\Api;

use App\Shared\Http\Controllers\Controller;
use App\Shared\Metrics\MetricsRegistry;
use App\Shared\Metrics\PrometheusTextFormat;
use Illuminate\Http\Response;

/**
 * Mesures metier pour Prometheus : GET /api/v1/internal/metrics (conteneur backend-internal).
 *
 * Lecteur autorise : le client Keycloak "intelliops-prometheus" (droit metrics:read).
 * Des comptages seulement (aucune donnee personnelle) : voir docs/architecture/monitoring.md.
 */
class MetricsController extends Controller
{
    public function __invoke(MetricsRegistry $registry): Response
    {
        return response(PrometheusTextFormat::render($registry->collect()), 200, [
            'Content-Type' => PrometheusTextFormat::CONTENT_TYPE,
            'Cache-Control' => 'no-store',
        ]);
    }
}
