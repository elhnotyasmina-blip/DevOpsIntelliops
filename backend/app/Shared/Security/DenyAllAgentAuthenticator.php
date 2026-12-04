<?php

namespace App\Shared\Security;

use Illuminate\Http\Request;

/**
 * Ferme par defaut : aucun agent n'est reconnu, les routes internes repondent 401.
 * Utilise quand l'emetteur Keycloak n'est pas configure (voir AppServiceProvider) :
 * un oubli de configuration ferme les routes internes au lieu de les ouvrir.
 */
final class DenyAllAgentAuthenticator implements AgentAuthenticator
{
    public function authenticate(Request $request): ?AgentIdentity
    {
        return null;
    }
}
