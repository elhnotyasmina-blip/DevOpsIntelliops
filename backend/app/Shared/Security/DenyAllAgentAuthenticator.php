<?php

namespace App\Shared\Security;

use Illuminate\Http\Request;

/**
 * PROVISOIRE, ferme par defaut : aucun agent n'est reconnu tant que la verification
 * des JWT Keycloak (ticket API-3) n'est pas en place. Les routes internes repondent 401.
 */
final class DenyAllAgentAuthenticator implements AgentAuthenticator
{
    public function authenticate(Request $request): ?AgentIdentity
    {
        return null;
    }
}
