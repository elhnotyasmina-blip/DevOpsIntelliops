<?php

namespace App\Shared\Http\Controllers\Api;

use App\Shared\Http\Controllers\Controller;
use App\Shared\Metrics\Http\HttpMetricsStore;
use App\Shared\Metrics\PrometheusTextFormat;
use Illuminate\Http\Response;

/**
 * Requetes HTTP du backend PUBLIC pour Prometheus : GET /metrics sur la porte dediee 9102.
 *
 * Seulement les compteurs HTTP de ce conteneur : les mesures metier sont lues sur
 * backend-internal (GET /api/v1/internal/metrics), pas deux fois.
 */
class HttpMetricsController extends Controller
{
    public function __invoke(HttpMetricsStore $store): Response
    {
        return response(PrometheusTextFormat::render($store->metrics()), 200, [
            'Content-Type' => PrometheusTextFormat::CONTENT_TYPE,
            'Cache-Control' => 'no-store',
        ]);
    }
}
