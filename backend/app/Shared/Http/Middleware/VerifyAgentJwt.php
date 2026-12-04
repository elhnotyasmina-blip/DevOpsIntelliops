<?php

namespace App\Shared\Http\Middleware;

use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditTrail;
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
 * Qui est reconnu depend de AgentAuthenticator (voir AppServiceProvider) : les agents
 * munis d'un JWT Keycloak valide, ou personne si Keycloak n'est pas configure.
 * L'identite reconnue est placee dans la requete : AgentIdentity::fromRequest($request).
 *
 * Journal d'audit : un agent RECONNU qui tente une route sans en avoir le droit (403)
 * est trace : bug, derive ou agent piege. Un jeton absent ou invalide (401) ne l'est pas :
 * n'importe qui peut en envoyer des milliers et remplir le journal. La raison du refus
 * est deja dans les logs de l'application (KeycloakAgentAuthenticator).
 */
class VerifyAgentJwt
{
    public function __construct(
        private readonly AgentAuthenticator $authenticator,
        private readonly AuditTrail $audit,
    ) {}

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
            $this->audit->record(AuditRecord::forAgent($identity, $request, AuditAction::AgentScopeDenied, details: [
                'required_scope' => $scope,
                'method' => $request->method(),
                'path' => '/'.$request->path(),
            ]));

            return response()->json(['message' => 'Forbidden.'], Response::HTTP_FORBIDDEN);
        }

        $request->attributes->set(AgentIdentity::class, $identity);

        return $next($request);
    }
}
