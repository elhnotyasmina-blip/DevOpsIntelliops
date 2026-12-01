<?php

namespace Tests\Concerns;

use App\Shared\Security\AgentAuthenticator;
use App\Shared\Security\AgentIdentity;
use Illuminate\Http\Request;

/**
 * Simule un agent authentifie sur les routes internes.
 *
 * Remplace seulement la reconnaissance de l'agent (AgentAuthenticator) : le controle des
 * droits du middleware "agent.jwt" reste le vrai. Un test ecrit ainsi reste valable
 * quand la verification Keycloak remplacera la version provisoire.
 *
 *     $this->actingAsAgent(['events:write'])->postJson('/api/v1/internal/events', $evenement);
 */
trait InteractsWithAgents
{
    /**
     * @param  list<string>  $scopes  droits de l'agent simule
     */
    protected function actingAsAgent(array $scopes = [], string $clientId = 'intelliops-agents'): static
    {
        $identity = new AgentIdentity($clientId, $scopes);

        $this->app->instance(AgentAuthenticator::class, new class($identity) implements AgentAuthenticator
        {
            public function __construct(private readonly AgentIdentity $identity) {}

            public function authenticate(Request $request): ?AgentIdentity
            {
                return $this->identity;
            }
        });

        return $this;
    }
}
