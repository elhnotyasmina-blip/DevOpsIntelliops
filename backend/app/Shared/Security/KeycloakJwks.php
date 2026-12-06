<?php

namespace App\Shared\Security;

use Firebase\JWT\JWK;
use Firebase\JWT\Key;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Throwable;

/**
 * Cles publiques de signature du royaume Keycloak (JWKS), pour verifier les JWT des agents.
 *
 * - Seules les cles de SIGNATURE RS256 sont gardees (Keycloak publie aussi une cle de chiffrement).
 * - Gardees en cache ; rechargees seulement quand un jeton utilise une cle inconnue
 *   (rotation des cles par Keycloak), au plus une fois par intervalle : un jeton forge
 *   avec un faux "kid" ne peut pas faire interroger Keycloak en boucle.
 * - Keycloak injoignable : les cles deja en cache restent utilisees.
 */
class KeycloakJwks
{
    private const CACHE_KEY = 'keycloak.jwks';

    // Deux verrous distincts : un premier chargement ne doit pas bloquer la prise en compte
    // d'une rotation de cle juste apres
    private const LOAD_LOCK_KEY = 'keycloak.jwks.load-lock';

    private const REFRESH_LOCK_KEY = 'keycloak.jwks.refresh-lock';

    /**
     * Cle publique de signature correspondant au "kid" d'un jeton, ou null si elle n'existe pas.
     */
    public function keyFor(string $kid): ?Key
    {
        $keys = $this->parse($this->cachedJwks());

        if (! isset($keys[$kid]) && $this->lockAcquired(self::REFRESH_LOCK_KEY)) {
            $keys = $this->parse($this->fetchAndCache());
        }

        return $keys[$kid] ?? null;
    }

    /**
     * @return list<array<string, mixed>>
     */
    private function cachedJwks(): array
    {
        $cached = Cache::get(self::CACHE_KEY);

        if (is_array($cached)) {
            return $cached;
        }

        // Cache vide (premier appel, ou Keycloak injoignable jusqu'ici) : un essai par intervalle
        return $this->lockAcquired(self::LOAD_LOCK_KEY) ? $this->fetchAndCache() : [];
    }

    /**
     * @return list<array<string, mixed>>
     */
    private function fetchAndCache(): array
    {
        try {
            $response = Http::timeout((int) config('services.keycloak.http_timeout'))
                ->acceptJson()
                ->get($this->jwksUrl())
                ->throw();

            $keys = $this->signingKeys($response->json('keys'));
        } catch (Throwable $exception) {
            Log::warning('Cles publiques Keycloak injoignables', ['error' => $exception->getMessage()]);

            $cached = Cache::get(self::CACHE_KEY);

            return is_array($cached) ? $cached : [];
        }

        Cache::put(self::CACHE_KEY, $keys, (int) config('services.keycloak.jwks_cache_seconds'));

        return $keys;
    }

    /**
     * Appel a Keycloak autorise au plus une fois par intervalle et par verrou (verrou atomique dans le cache).
     */
    private function lockAcquired(string $lock): bool
    {
        return Cache::add($lock, true, (int) config('services.keycloak.jwks_refresh_min_interval'));
    }

    /**
     * Garde seulement les cles RSA de signature RS256, avec un identifiant.
     *
     * @return list<array<string, mixed>>
     */
    private function signingKeys(mixed $keys): array
    {
        if (! is_array($keys)) {
            return [];
        }

        return array_values(array_filter($keys, fn (mixed $key) => is_array($key)
            && ($key['kty'] ?? null) === 'RSA'
            && ($key['use'] ?? 'sig') === 'sig'
            && ($key['alg'] ?? 'RS256') === 'RS256'
            && is_string($key['kid'] ?? null) && $key['kid'] !== ''));
    }

    /**
     * @param  list<array<string, mixed>>  $jwks
     * @return array<string, Key> cles indexees par "kid"
     */
    private function parse(array $jwks): array
    {
        if ($jwks === []) {
            return [];
        }

        try {
            return JWK::parseKeySet(['keys' => $jwks], 'RS256');
        } catch (Throwable $exception) {
            Log::warning('Cles publiques Keycloak illisibles', ['error' => $exception->getMessage()]);

            return [];
        }
    }

    private function jwksUrl(): string
    {
        $configured = config('services.keycloak.jwks_url');

        if (is_string($configured) && $configured !== '') {
            return $configured;
        }

        return rtrim((string) config('services.keycloak.issuer'), '/').'/protocol/openid-connect/certs';
    }
}
