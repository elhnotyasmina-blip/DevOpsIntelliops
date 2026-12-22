<?php

namespace App\Shared\Metrics\Http;

use App\Shared\Metrics\MetricsCollector;

/**
 * Requetes HTTP du conteneur, dans GET /api/v1/internal/metrics (backend-internal : appels des
 * agents). Le backend public les expose sur sa porte dediee 9102 (HttpMetricsController).
 */
final class HttpMetricsCollector implements MetricsCollector
{
    public function __construct(private readonly HttpMetricsStore $store) {}

    public function name(): string
    {
        return 'http';
    }

    public function collect(): array
    {
        return $this->store->metrics();
    }
}
