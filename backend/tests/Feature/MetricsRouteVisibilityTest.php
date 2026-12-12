<?php

namespace Tests\Feature;

use App\Shared\Http\Middleware\EnsureMetricsPort;
use App\Shared\Metrics\Http\ApcuHttpMetricsStore;
use Tests\Concerns\IssuesKeycloakTokens;
use Tests\TestCase;

/**
 * Backend PUBLIC : ses mesures HTTP ne sont servies que sur la porte 9102 (Apache), avec le
 * jeton Keycloak de Prometheus (decision B2). Jamais de mesures metier ici.
 */
class MetricsRouteVisibilityTest extends TestCase
{
    use IssuesKeycloakTokens;

    protected function setUp(): void
    {
        parent::setUp();

        $this->configureKeycloak();
        $this->fakeJwks([$this->jwk('kid-1')]);
    }

    /**
     * Requete arrivee par la porte 9102 : variable posee par Apache (docker/apache.conf).
     */
    private function throughMetricsPort(): static
    {
        return $this->withServerVariables([EnsureMetricsPort::SERVER_VARIABLE => '1']);
    }

    public function test_metrics_are_not_served_on_the_application_port(): void
    {
        // Meme avec le bon jeton : le port 8080 ne connait pas les mesures
        $this->withToken($this->tokenFor('intelliops-prometheus'))->get('/metrics')->assertNotFound();
        $this->get('/api/v1/internal/metrics')->assertNotFound();
    }

    public function test_host_header_or_client_header_cannot_fake_the_metrics_port(): void
    {
        $token = $this->tokenFor('intelliops-prometheus');

        $this->withToken($token)->get('http://backend:9102/metrics')->assertNotFound();
        $this->withToken($token)->withHeaders(['Host' => 'backend:9102'])->get('/metrics')->assertNotFound();
        $this->withToken($token)->withHeaders([EnsureMetricsPort::SERVER_VARIABLE => '1'])->get('/metrics')->assertNotFound();
    }

    public function test_metrics_port_requires_the_prometheus_token(): void
    {
        $this->throughMetricsPort()->get('/metrics')->assertUnauthorized();

        // Un agent n'est pas reconnu par le backend public, meme avec un jeton valide
        $this->throughMetricsPort()
            ->withToken($this->tokenFor('intelliops-agent-extraction'))
            ->get('/metrics')
            ->assertUnauthorized();
    }

    public function test_prometheus_reads_http_metrics_only(): void
    {
        if (ApcuHttpMetricsStore::available()) {
            app(ApcuHttpMetricsStore::class)->flush();
        }
        $this->getJson('/api/v1/meta/enums')->assertUnauthorized();

        $body = (string) $this->throughMetricsPort()
            ->withToken($this->tokenFor('intelliops-prometheus'))
            ->get('/metrics')
            ->assertOk()
            ->assertHeader('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
            ->getContent();

        $this->assertStringContainsString('# TYPE intelliops_http_requests_total counter', $body);
        $this->assertStringContainsString('# TYPE intelliops_http_request_duration_seconds histogram', $body);
        if (ApcuHttpMetricsStore::available()) {
            $this->assertStringContainsString('intelliops_http_requests_total{route="meta.enums",method="GET",status="4xx"} 1', $body);
        }
        // Les mesures metier sont lues sur backend-internal, pas deux fois
        $this->assertStringNotContainsString('intelliops_users', $body);
    }
}
