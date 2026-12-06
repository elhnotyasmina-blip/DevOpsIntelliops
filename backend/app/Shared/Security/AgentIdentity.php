<?php

namespace App\Shared\Security;

use Illuminate\Http\Request;
use LogicException;

/**
 * Agent authentifie sur une route interne : client Keycloak et droits accordes.
 * Placee dans la requete par le middleware "agent.jwt", lue par les services (audit).
 */
final readonly class AgentIdentity
{
    /**
     * @param  list<string>  $scopes  droits accordes, par exemple ["events:write"]
     */
    public function __construct(
        public string $clientId,
        public array $scopes,
    ) {}

    public function hasScope(string $scope): bool
    {
        return in_array($scope, $this->scopes, true);
    }

    /**
     * Identite de l'agent d'une requete deja passee par le middleware "agent.jwt".
     */
    public static function fromRequest(Request $request): self
    {
        $identity = $request->attributes->get(self::class);

        if (! $identity instanceof self) {
            throw new LogicException('Aucun agent authentifie : la route doit passer par le middleware agent.jwt.');
        }

        return $identity;
    }
}
