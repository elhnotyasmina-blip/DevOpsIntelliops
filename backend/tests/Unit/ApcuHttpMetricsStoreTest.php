<?php

namespace Tests\Unit;

use App\Shared\Metrics\Http\ApcuHttpMetricsStore;
use App\Shared\Metrics\PrometheusTextFormat;
use PHPUnit\Framework\TestCase;

class ApcuHttpMetricsStoreTest extends TestCase
{
    private ApcuHttpMetricsStore $store;

    protected function setUp(): void
    {
        parent::setUp();

        if (! ApcuHttpMetricsStore::available()) {
            $this->markTestSkipped('APCu absent (image de test : apc.enable_cli = 1)');
        }

        $this->store = new ApcuHttpMetricsStore;
        $this->store->flush();
    }

    protected function tearDown(): void
    {
        if (ApcuHttpMetricsStore::available()) {
            $this->store->flush();
        }

        parent::tearDown();
    }

    public function test_counts_requests_and_builds_a_cumulative_histogram(): void
    {
        $this->store->record('incidents.show', 'GET', '2xx', 0.03);
        $this->store->record('incidents.show', 'GET', '2xx', 0.3);
        $this->store->record('incidents.show', 'GET', '5xx', 12.0); // plus lent que le dernier palier

        $text = PrometheusTextFormat::render($this->store->metrics());

        $this->assertStringContainsString('intelliops_http_requests_total{route="incidents.show",method="GET",status="2xx"} 2', $text);
        $this->assertStringContainsString('intelliops_http_requests_total{route="incidents.show",method="GET",status="5xx"} 1', $text);

        $histogram = 'intelliops_http_request_duration_seconds';
        $this->assertStringContainsString("{$histogram}_bucket{route=\"incidents.show\",method=\"GET\",le=\"0.05\"} 1", $text);
        $this->assertStringContainsString("{$histogram}_bucket{route=\"incidents.show\",method=\"GET\",le=\"0.25\"} 1", $text);
        $this->assertStringContainsString("{$histogram}_bucket{route=\"incidents.show\",method=\"GET\",le=\"0.5\"} 2", $text);
        $this->assertStringContainsString("{$histogram}_bucket{route=\"incidents.show\",method=\"GET\",le=\"10\"} 2", $text);
        $this->assertStringContainsString("{$histogram}_bucket{route=\"incidents.show\",method=\"GET\",le=\"+Inf\"} 3", $text);
        $this->assertStringContainsString("{$histogram}_sum{route=\"incidents.show\",method=\"GET\"} 12.33", $text);
        $this->assertStringContainsString("{$histogram}_count{route=\"incidents.show\",method=\"GET\"} 3", $text);
    }

    public function test_flush_resets_the_counters(): void
    {
        $this->store->record('meta.enums', 'GET', '2xx', 0.01);
        $this->store->flush();

        $this->assertStringNotContainsString('meta.enums', PrometheusTextFormat::render($this->store->metrics()));
    }
}
