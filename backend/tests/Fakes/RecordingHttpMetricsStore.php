<?php

namespace Tests\Fakes;

use App\Shared\Metrics\Http\HttpMetricsStore;

/**
 * Garde en memoire les requetes comptees, pour verifier les etiquettes dans les tests.
 */
final class RecordingHttpMetricsStore implements HttpMetricsStore
{
    /** @var list<array{route: string, method: string, status: string, seconds: float}> */
    public array $records = [];

    public function record(string $route, string $method, string $status, float $seconds): void
    {
        $this->records[] = compact('route', 'method', 'status', 'seconds');
    }

    public function metrics(): array
    {
        return [];
    }
}
