<?php

namespace App\Shared\Security;

use Firebase\JWT\JWT;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;
use stdClass;
use Throwable;

/**
 * Reconnait un agent par son JWT Keycloak (en-tete "Authorization: Bearer ...", ADR 0004).
 *
 * Le jeton est accepte seulement si, dans l'ordre :
 *  1. son algorithme est RS256 (refuse "none", HS256... avant toute verification) ;
 *  2. sa signature est valide avec une cle publique de Keycloak (KeycloakJwks) ;
 *  3. il contient une expiration, non depassee (tolerance d'horloge : config leeway) ;
 *  4. il vient du bon emetteur (iss), est destine au backend (aud), a ete demande par un
 *     client autorise (azp : agent 1, 2, 3 ou orchestrateur) et est un jeton d'acces (typ "Bearer").
 * Ses droits viennent du claim "scope" : chaque client n'a que les siens, et chaque route
 * exige le sien (middleware agent.jwt). Tout refus renvoie null (le middleware repond 401) ;
 * la raison est journalisee, jamais le jeton.
 */
class KeycloakAgentAuthenticator implements AgentAuthenticator
{
    public function __construct(private readonly KeycloakJwks $jwks) {}

    public function authenticate(Request $request): ?AgentIdentity
    {
        $token = $request->bearerToken();

        if ($token === null || $token === '') {
            return null;
        }

        $header = $this->header($token);

        if (($header['alg'] ?? null) !== 'RS256' || ! is_string($header['kid'] ?? null)) {
            return $this->refuse('algorithme ou identifiant de cle invalide');
        }

        $key = $this->jwks->keyFor($header['kid']);

        if ($key === null) {
            return $this->refuse('cle de signature inconnue');
        }

        try {
            JWT::$leeway = (int) config('services.keycloak.leeway');
            $claims = JWT::decode($token, $key);
        } catch (Throwable $exception) {
            return $this->refuse('jeton invalide : '.class_basename($exception));
        }

        return $this->identityFrom($claims);
    }

    private function identityFrom(stdClass $claims): ?AgentIdentity
    {
        if (! isset($claims->exp)) {
            return $this->refuse('expiration absente');
        }

        $issuer = (string) config('services.keycloak.issuer');
        if ($issuer === '' || ($claims->iss ?? null) !== $issuer) {
            return $this->refuse('emetteur inattendu');
        }

        $audiences = is_array($claims->aud ?? null) ? $claims->aud : [$claims->aud ?? null];
        if (! in_array(config('services.keycloak.audience'), $audiences, true)) {
            return $this->refuse('destinataire inattendu');
        }

        $clientId = $claims->azp ?? null;
        // Conteneur public : seulement Prometheus ; backend-internal : agents et Prometheus
        $allowed = config('app.internal_api')
            ? config('services.keycloak.allowed_clients')
            : config('services.keycloak.public_allowed_clients');
        if (! is_string($clientId) || ! in_array($clientId, (array) $allowed, true)) {
            return $this->refuse('client inattendu');
        }

        if (($claims->typ ?? null) !== 'Bearer') {
            return $this->refuse("pas un jeton d'acces");
        }

        $scopes = is_string($claims->scope ?? null)
            ? array_values(array_filter(explode(' ', $claims->scope)))
            : [];

        return new AgentIdentity($clientId, $scopes);
    }

    /**
     * En-tete du JWT (lu sans le faire confiance : sert seulement a choisir la cle).
     *
     * @return array<string, mixed>
     */
    private function header(string $token): array
    {
        $encoded = explode('.', $token, 2)[0];
        $json = base64_decode(strtr($encoded, '-_', '+/'), true);
        $header = $json === false ? null : json_decode($json, true);

        return is_array($header) ? $header : [];
    }

    private function refuse(string $reason): null
    {
        Log::info('Jeton agent refuse', ['reason' => $reason]);

        return null;
    }
}
