<?php

namespace App\Shared\Security;

use Illuminate\Http\Request;

/**
 * Reconnait l'agent qui appelle une route interne.
 *
 * Implementation choisie dans AppServiceProvider :
 *  - DenyAllAgentAuthenticator : provisoire, refuse tout (en attendant Keycloak) ;
 *  - verification des JWT Keycloak : ticket API-3.
 * Les tests la remplacent par actingAsAgent() (tests/Concerns/InteractsWithAgents.php).
 */
interface AgentAuthenticator
{
    /**
     * L'agent authentifie, ou null si la requete ne prouve pas son identite.
     */
    public function authenticate(Request $request): ?AgentIdentity;
}
