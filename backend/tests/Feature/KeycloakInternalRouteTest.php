<?php

namespace Tests\Feature;

use Tests\Concerns\IssuesKeycloakTokens;
use Tests\Fixtures\InternalApiModule\FixtureModuleServiceProvider;
use Tests\InternalApiTestCase;

/**
 * De bout en bout dans le conteneur backend-internal : JWT Keycloak -> middleware agent.jwt -> route.
 */
class KeycloakInternalRouteTest extends InternalApiTestCase
{
    use IssuesKeycloakTokens;

    protected function setUp(): void
    {
        parent::setUp();

        $this->configureKeycloak();
        $this->fakeJwks([$this->jwk('kid-1')]);
        $this->app->register(FixtureModuleServiceProvider::class);
    }

    public function test_agent_with_the_route_scope_reaches_the_route(): void
    {
        $this->withToken($this->keycloakToken(['scope' => 'fixture:write']))
            ->postJson('/api/v1/internal/fixture-scoped')
            ->assertOk()
            ->assertJson(['client_id' => 'intelliops-agent-extraction']);
    }

    public function test_only_the_extraction_agent_can_send_events(): void
    {
        $this->withToken($this->tokenFor('intelliops-agent-extraction'))
            ->postJson('/api/v1/internal/fixture-events')
            ->assertOk()
            ->assertJson(['client_id' => 'intelliops-agent-extraction']);

        // Chaque autre identite est authentifiee... mais n'a pas le droit events:write
        foreach (['intelliops-agent-analysis', 'intelliops-agent-notification', 'intelliops-orchestrator'] as $clientId) {
            $this->withToken($this->tokenFor($clientId))
                ->postJson('/api/v1/internal/fixture-events')
                ->assertForbidden();
        }
    }

    public function test_agent_without_the_route_scope_is_forbidden(): void
    {
        $this->withToken($this->keycloakToken(['scope' => 'events:write']))
            ->postJson('/api/v1/internal/fixture-scoped')
            ->assertForbidden();
    }

    public function test_invalid_token_is_unauthenticated(): void
    {
        $this->withToken($this->keycloakToken(['iss' => 'http://evil/realms/intelliops']))
            ->postJson('/api/v1/internal/fixture-scoped')
            ->assertUnauthorized();
    }

    public function test_request_without_token_is_unauthenticated(): void
    {
        $this->postJson('/api/v1/internal/fixture-scoped')->assertUnauthorized();
    }
}
