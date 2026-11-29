<?php

namespace App\Shared\Http\Middleware;

use App\Shared\Security\AgentAuthenticator;
use App\Shared\Security\AgentIdentity;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Authentification des agents sur les routes internes (alias "agent.jwt").
 *
 * - "agent.jwt"              : l'agent doit etre reconnu, sinon 401 ;
 * - "agent.jwt:events:write" : il doit en plus avoir ce droit, sinon 403.
 *
 * Qui est reconnu depend de AgentAuthenticator (voir AppServiceProvider). Tant que la
 * verification Keycloak (API-3) n'existe pas, personne ne l'est : ferme par defaut.
 * L'identite reconnue est placee dans la requete : AgentIdentity::fromRequest($request).
 */
class VerifyAgentJwt
{
    public function __construct(private readonly AgentAuthenticator $authenticator) {}

    public function handle(Request $request, Closure $next, ?string $scope = null): Response
    {
        $identity = $request->attributes->get(AgentIdentity::class);

        if (! $identity instanceof AgentIdentity) {
            $identity = $this->authenticator->authenticate($request);
        }

        if ($identity === null) {
            return response()->json(['message' => 'Unauthenticated.'], Response::HTTP_UNAUTHORIZED);
        }

        if ($scope !== null && ! $identity->hasScope($scope)) {
            return response()->json(['message' => 'Forbidden.'], Response::HTTP_FORBIDDEN);
        }

        $request->attributes->set(AgentIdentity::class, $identity);

        return $next($request);
    }
}
