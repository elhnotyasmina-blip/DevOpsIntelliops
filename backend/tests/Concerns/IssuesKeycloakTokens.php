<?php

namespace Tests\Concerns;

use Firebase\JWT\JWT;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use RuntimeException;

/**
 * Fabrique des JWT "comme Keycloak" pour les tests, sans Keycloak reel :
 * paires de cles RSA generees, cles publiques (JWKS) simulees avec Http::fake().
 */
trait IssuesKeycloakTokens
{
    protected string $keycloakIssuer = 'http://keycloak:8080/realms/intelliops';

    /**
     * Droits de chaque identite, tels que definis dans infra/keycloak/realm-intelliops.json
     * (contrat d'echange, section 4).
     *
     * @var array<string, list<string>>
     */
    protected array $agentRights = [
        'intelliops-agent-extraction' => ['events:write'],
        'intelliops-agent-analysis' => ['events:ignore', 'incidents:write', 'settings:read'],
        'intelliops-agent-notification' => ['recipients:read', 'notifications:write'],
        'intelliops-orchestrator' => ['approvals:write', 'actions:report'],
        'intelliops-prometheus' => ['metrics:read'],
    ];

    /**
     * Jeton d'une identite avec exactement ses droits.
     */
    protected function tokenFor(string $clientId): string
    {
        return $this->keycloakToken([
            'azp' => $clientId,
            'scope' => implode(' ', $this->agentRights[$clientId]),
            'sub' => "service-account-{$clientId}",
        ]);
    }

    /** @var array<string, array{private: string, jwk: array<string, string>}> */
    private static array $rsaKeys = [];

    /**
     * Configure le backend comme le conteneur backend-internal (emetteur Keycloak connu).
     */
    protected function configureKeycloak(): void
    {
        config([
            'services.keycloak.issuer' => $this->keycloakIssuer,
            'services.keycloak.jwks_url' => null,
        ]);
        Cache::flush();
    }

    protected function jwksUrl(): string
    {
        return $this->keycloakIssuer.'/protocol/openid-connect/certs';
    }

    /**
     * Simule les cles publiques publiees par Keycloak (une reponse par appel, dans l'ordre).
     *
     * @param  list<array<string, string>>  ...$responses  listes de JWK
     */
    protected function fakeJwks(array ...$responses): void
    {
        $sequence = Http::sequence();
        foreach ($responses as $keys) {
            $sequence->push(['keys' => $keys]);
        }

        Http::fake([$this->jwksUrl() => $sequence]);
    }

    /**
     * Cle publique (JWK) de la paire nommee $kid, generee au premier appel.
     *
     * @return array<string, string>
     */
    protected function jwk(string $kid, string $use = 'sig', string $alg = 'RS256'): array
    {
        return [...$this->rsaKey($kid)['jwk'], 'use' => $use, 'alg' => $alg];
    }

    /**
     * Claims d'un jeton d'acces valide, tel que Keycloak l'emet pour les agents.
     *
     * @return array<string, mixed>
     */
    protected function validClaims(): array
    {
        return [
            'iss' => $this->keycloakIssuer,
            'aud' => 'intelliops-backend',
            'azp' => 'intelliops-agent-extraction',
            'typ' => 'Bearer',
            'scope' => 'events:write',
            'sub' => 'service-account-intelliops-agent-extraction',
            'iat' => time(),
            'exp' => time() + 300,
        ];
    }

    /**
     * JWT signe en RS256 par la cle privee de la paire $kid.
     *
     * @param  array<string, mixed>  $overrides  claims a changer ; valeur null = claim retire
     */
    protected function keycloakToken(array $overrides = [], string $kid = 'kid-1', ?string $signWithKid = null): string
    {
        $claims = array_filter([...$this->validClaims(), ...$overrides], fn ($value) => $value !== null);

        return JWT::encode($claims, $this->rsaKey($signWithKid ?? $kid)['private'], 'RS256', $kid);
    }

    /**
     * @return array{private: string, jwk: array<string, string>}
     */
    private function rsaKey(string $kid): array
    {
        if (isset(self::$rsaKeys[$kid])) {
            return self::$rsaKeys[$kid];
        }

        $options = ['private_key_bits' => 2048, 'private_key_type' => OPENSSL_KEYTYPE_RSA];
        $key = openssl_pkey_new($options);

        // Windows : PHP ne trouve pas toujours sa configuration OpenSSL ; Linux/Docker/CI : inutile
        $windowsConfig = dirname(PHP_BINARY).'/extras/ssl/openssl.cnf';
        if ($key === false && is_file($windowsConfig)) {
            $options['config'] = $windowsConfig;
            $key = openssl_pkey_new($options);
        }

        if ($key === false || ! openssl_pkey_export($key, $private, null, $options)) {
            throw new RuntimeException('Generation de la cle RSA de test impossible : '.openssl_error_string());
        }

        $rsa = openssl_pkey_get_details($key)['rsa'];
        $base64url = fn (string $binary) => rtrim(strtr(base64_encode($binary), '+/', '-_'), '=');

        return self::$rsaKeys[$kid] = [
            'private' => $private,
            'jwk' => ['kty' => 'RSA', 'kid' => $kid, 'n' => $base64url($rsa['n']), 'e' => $base64url($rsa['e'])],
        ];
    }
}
