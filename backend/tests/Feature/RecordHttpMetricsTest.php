<?php

namespace Tests\Feature;

use App\Shared\Metrics\Http\HttpMetricsStore;
use Tests\Fakes\RecordingHttpMetricsStore;
use Tests\TestCase;

/**
 * Comptage des requetes HTTP (decision B4) : etiquettes bornees, sans donnee personnelle.
 */
class RecordHttpMetricsTest extends TestCase
{
    private RecordingHttpMetricsStore $store;

    protected function setUp(): void
    {
        parent::setUp();

        $this->store = new RecordingHttpMetricsStore;
        $this->app->instance(HttpMetricsStore::class, $this->store);
    }

    public function test_counts_the_route_name_method_and_status_family(): void
    {
        $this->getJson('/api/v1/meta/enums')->assertUnauthorized();

        $this->assertCount(1, $this->store->records);
        $record = $this->store->records[0];
        $this->assertSame(['meta.enums', 'GET', '4xx'], [$record['route'], $record['method'], $record['status']]);
        $this->assertGreaterThan(0, $record['seconds']);
    }

    public function test_unknown_addresses_share_one_label(): void
    {
        // Un robot qui essaie des adresses ne cree pas une serie par adresse
        $this->get('/wp-admin/install.php?user=victime@example.com')->assertNotFound();
        $this->get('/api/v1/incidents-inconnus/4521')->assertNotFound();

        $this->assertSame(['aucune', 'aucune'], array_column($this->store->records, 'route'));
        $this->assertStringNotContainsString('victime', json_encode($this->store->records, JSON_THROW_ON_ERROR));
    }

    public function test_unexpected_methods_are_grouped(): void
    {
        $this->call('PROPFIND', '/api/v1/meta/enums');

        $this->assertSame('OTHER', $this->store->records[0]['method']);
    }

    public function test_health_check_and_metrics_routes_are_not_counted(): void
    {
        $this->get('/up')->assertOk();
        $this->get('/metrics')->assertNotFound(); // port 8080 : 404 (route des mesures, non comptee)

        $this->assertSame([], $this->store->records);
    }
}
