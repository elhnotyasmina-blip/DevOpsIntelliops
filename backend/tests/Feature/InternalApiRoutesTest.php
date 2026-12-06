<?php

namespace Tests\Feature;

use Illuminate\Support\Facades\RateLimiter;
use Tests\Concerns\ConfiguresInternalApi;
use Tests\Concerns\InteractsWithAgents;
use Tests\Fixtures\InternalApiModule\FixtureModuleServiceProvider;
use Tests\TestCase;

/**
 * Separation des routes entre les deux conteneurs (config app.internal_api) :
 *  - "backend" (public) : routes du tableau de bord, jamais les routes internes ;
 *  - "backend-internal" (reseau backend-net) : routes des agents, jamais les routes publiques.
 */
class InternalApiRoutesTest extends TestCase
{
    use ConfiguresInternalApi;
    use InteractsWithAgents;

    protected function tearDown(): void
    {
        parent::tearDown();

        $this->setInternalApi(null);
    }

    public function test_public_container_serves_dashboard_routes_only(): void
    {
        $this->bootContainer(internal: false);

        $this->getJson('/api/v1/fixture-public')->assertNoContent();
        $this->postJson('/api/v1/internal/fixture-internal')->assertNotFound();
    }

    public function test_internal_container_serves_agent_routes_only(): void
    {
        $this->bootContainer(internal: true);

        $this->getJson('/api/v1/fixture-public')->assertNotFound();
        $this->actingAsAgent()->postJson('/api/v1/internal/fixture-internal')->assertNoContent();
    }

    public function test_internal_routes_are_closed_without_keycloak_configuration(): void
    {
        $this->bootContainer(internal: true);

        // Ni actingAsAgent ni emetteur Keycloak configure : personne n'est reconnu
        $this->postJson('/api/v1/internal/fixture-internal')->assertUnauthorized();
    }

    public function test_route_scope_is_required(): void
    {
        $this->bootContainer(internal: true);

        $this->actingAsAgent(['other:write'])->postJson('/api/v1/internal/fixture-scoped')->assertForbidden();
        $this->actingAsAgent(['fixture:write'])->postJson('/api/v1/internal/fixture-scoped')
            ->assertOk()
            ->assertJson(['client_id' => 'intelliops-agent-extraction']);
    }

    public function test_real_public_routes_are_absent_from_internal_container(): void
    {
        $this->bootContainer(internal: false);
        $this->getJson('/api/v1/users/me')->assertUnauthorized();
        $this->get('/sanctum/csrf-cookie')->assertNoContent();

        $this->bootContainer(internal: true);
        $this->getJson('/api/v1/users/me')->assertNotFound();
        $this->get('/sanctum/csrf-cookie')->assertNotFound();
    }

    public function test_health_route_exists_in_both_containers(): void
    {
        // Utilisee par le healthcheck Docker de chaque conteneur
        $this->bootContainer(internal: false);
        $this->get('/up')->assertOk();

        $this->bootContainer(internal: true);
        $this->get('/up')->assertOk();
    }

    public function test_internal_routes_are_rate_limited(): void
    {
        $this->bootContainer(internal: true);

        $this->assertNotNull(RateLimiter::limiter('agents'));
    }

    /**
     * Redemarre l'application comme le conteneur demande : les routes sont enregistrees au demarrage.
     */
    private function bootContainer(bool $internal): void
    {
        $this->setInternalApi($internal);
        $this->refreshApplication();
        $this->app->register(FixtureModuleServiceProvider::class);
    }
}
