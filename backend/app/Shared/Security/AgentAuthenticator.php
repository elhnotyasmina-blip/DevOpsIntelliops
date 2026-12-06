<?php

namespace App\Shared\Security;

use Illuminate\Http\Request;

/**
 * Reconnait l'agent qui appelle une route interne.
 *
 * Implementation choisie dans AppServiceProvider :
 *  - KeycloakAgentAuthenticator : JWT Keycloak (ADR 0004), si l'emetteur est configure ;
 *  - DenyAllAgentAuthenticator : sinon, refuse tout (ferme par defaut).
 * Les tests la remplacent par actingAsAgent() (tests/Concerns/InteractsWithAgents.php).
 */
interface AgentAuthenticator
{
    /**
     * L'agent authentifie, ou null si la requete ne prouve pas son identite.
     */
    public function authenticate(Request $request): ?AgentIdentity;
}
