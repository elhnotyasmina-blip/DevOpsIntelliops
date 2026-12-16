<?php

namespace Tests\Feature;

use App\Shared\Security\AgentAuthenticator;
use App\Shared\Security\AgentIdentity;
use App\Shared\Security\DenyAllAgentAuthenticator;
use App\Shared\Security\KeycloakAgentAuthenticator;
use Firebase\JWT\JWT;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Http;
use Tests\Concerns\IssuesKeycloakTokens;
use Tests\TestCase;

/**
 * Verification des JWT Keycloak des agents (ADR 0004), sans Keycloak reel.
 * Chaque test declare ce que Keycloak publie comme cles (fakeJwks).
 */
class KeycloakAgentAuthenticatorTest extends TestCase
{
    use IssuesKeycloakTokens;

    protected function setUp(): void
    {
        parent::setUp();

        $this->configureKeycloak();
        // Contexte reel de l'authentification des agents : le conteneur backend-internal
        config(['app.internal_api' => true]);
    }

    public function test_valid_token_gives_the_agent_identity_and_its_scopes(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $identity = $this->authenticate($this->keycloakToken(['scope' => 'events:write incidents:write']));

        $this->assertNotNull($identity);
        $this->assertSame('intelliops-agent-extraction', $identity->clientId);
        $this->assertSame(['events:write', 'incidents:write'], $identity->scopes);
    }

    public function test_request_without_token_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $this->assertNull(app(KeycloakAgentAuthenticator::class)->authenticate(Request::create('/')));
    }

    public function test_expired_token_is_refused_beyond_clock_tolerance(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $this->assertNull($this->authenticate($this->keycloakToken(['iat' => time() - 400, 'exp' => time() - 60])));
        // Dans la tolerance d'horloge (30 s) : accepte
        $this->assertNotNull($this->authenticate($this->keycloakToken(['iat' => time() - 310, 'exp' => time() - 10])));
    }

    public function test_token_without_expiration_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $this->assertNull($this->authenticate($this->keycloakToken(['exp' => null])));
    }

    public function test_token_from_another_issuer_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $this->assertNull($this->authenticate($this->keycloakToken(['iss' => 'http://localhost:8180/realms/intelliops'])));
    }

    public function test_token_for_another_audience_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $this->assertNull($this->authenticate($this->keycloakToken(['aud' => 'account'])));
        // Plusieurs destinataires, dont le backend : accepte
        $this->assertNotNull($this->authenticate($this->keycloakToken(['aud' => ['account', 'intelliops-backend']])));
    }

    public function test_token_requested_by_another_client_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $this->assertNull($this->authenticate($this->keycloakToken(['azp' => 'intelliops-frontend'])));
        // Ancien client unique, remplace par une identite par agent
        $this->assertNull($this->authenticate($this->keycloakToken(['azp' => 'intelliops-agents'])));
    }

    public function test_each_agent_identity_is_recognised_with_its_own_rights(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        foreach ($this->agentRights as $clientId => $rights) {
            $identity = $this->authenticate($this->tokenFor($clientId));

            $this->assertNotNull($identity, $clientId);
            $this->assertSame($clientId, $identity->clientId);
            $this->assertSame($rights, $identity->scopes, $clientId);
        }
    }

    public function test_public_container_recognises_prometheus_only(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);
        config(['app.internal_api' => false]);

        $identity = $this->authenticate($this->tokenFor('intelliops-prometheus'));
        $this->assertNotNull($identity);
        $this->assertSame(['metrics:read'], $identity->scopes);

        // Le backend public ne reconnait aucun agent (ADR 0004), meme avec un jeton valide
        foreach (array_diff(array_keys($this->agentRights), ['intelliops-prometheus']) as $clientId) {
            $this->assertNull($this->authenticate($this->tokenFor($clientId)), $clientId);
        }
    }

    public function test_id_token_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        $this->assertNull($this->authenticate($this->keycloakToken(['typ' => 'ID'])));
    }

    public function test_token_signed_with_another_key_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        // En-tete "kid-1", mais signe avec une autre cle privee
        $this->assertNull($this->authenticate($this->keycloakToken(kid: 'kid-1', signWithKid: 'attacker')));
    }

    public function test_unsigned_token_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);
        $base64url = fn (array $data) => rtrim(strtr(base64_encode((string) json_encode($data)), '+/', '-_'), '=');
        $token = $base64url(['alg' => 'none', 'kid' => 'kid-1']).'.'.$base64url($this->validClaims()).'.';

        $this->assertNull($this->authenticate($token));
    }

    public function test_hs256_token_signed_with_the_public_key_is_refused(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')]);

        // Attaque classique : signer en HS256 avec la cle PUBLIQUE comme secret
        $token = JWT::encode($this->validClaims(), (string) json_encode($this->jwk('kid-1')), 'HS256', 'kid-1');

        $this->assertNull($this->authenticate($token));
    }

    public function test_new_keycloak_key_is_fetched_after_rotation(): void
    {
        // 1er appel : seulement kid-1 ; 2e appel (rotation) : kid-1 et kid-2
        $this->fakeJwks([$this->jwk('kid-1')], [$this->jwk('kid-1'), $this->jwk('kid-2')]);

        $this->assertNotNull($this->authenticate($this->keycloakToken(kid: 'kid-1')));
        $this->assertNotNull($this->authenticate($this->keycloakToken(kid: 'kid-2')));
        Http::assertSentCount(2);
    }

    public function test_unknown_keys_cannot_make_the_backend_call_keycloak_in_a_loop(): void
    {
        $this->fakeJwks([$this->jwk('kid-1')], [$this->jwk('kid-1')], [$this->jwk('kid-1')]);

        $this->authenticate($this->keycloakToken(kid: 'kid-1'));
        $this->authenticate($this->keycloakToken(kid: 'forged-1', signWithKid: 'attacker'));
        $this->authenticate($this->keycloakToken(kid: 'forged-2', signWithKid: 'attacker'));
        $this->authenticate($this->keycloakToken(kid: 'forged-3', signWithKid: 'attacker'));

        // Chargement initial + UN seul rechargement force par intervalle, malgre 3 faux "kid"
        Http::assertSentCount(2);
    }

    public function test_keycloak_unreachable_refuses_without_error(): void
    {
        Http::fake([$this->jwksUrl() => Http::response('Service Unavailable', 503)]);

        $this->assertNull($this->authenticate($this->keycloakToken()));
    }

    public function test_cached_keys_still_work_when_keycloak_becomes_unreachable(): void
    {
        Http::fake([$this->jwksUrl() => Http::sequence()
            ->push(['keys' => [$this->jwk('kid-1')]])
            ->pushStatus(503)]);

        $this->assertNotNull($this->authenticate($this->keycloakToken()));
        $this->assertNotNull($this->authenticate($this->keycloakToken()));
    }

    public function test_encryption_key_is_never_used_to_verify_signatures(): void
    {
        $this->fakeJwks(
            [$this->jwk('kid-1'), $this->jwk('enc-key', use: 'enc', alg: 'RSA-OAEP')],
            [$this->jwk('kid-1'), $this->jwk('enc-key', use: 'enc', alg: 'RSA-OAEP')],
        );

        // Bien signe avec la cle "enc-key"... mais c'est une cle de chiffrement : refuse
        $this->assertNull($this->authenticate($this->keycloakToken(kid: 'enc-key')));
        // La cle de signature, elle, fonctionne
        $this->assertNotNull($this->authenticate($this->keycloakToken(kid: 'kid-1')));
    }

    public function test_without_keycloak_configuration_nobody_is_recognised(): void
    {
        config(['services.keycloak.issuer' => null]);

        $this->assertInstanceOf(DenyAllAgentAuthenticator::class, app(AgentAuthenticator::class));
    }

    public function test_with_keycloak_configuration_the_keycloak_authenticator_is_used(): void
    {
        $this->assertInstanceOf(KeycloakAgentAuthenticator::class, app(AgentAuthenticator::class));
    }

    private function authenticate(string $token): ?AgentIdentity
    {
        $request = Request::create('/', 'POST', server: ['HTTP_AUTHORIZATION' => "Bearer {$token}"]);

        return app(KeycloakAgentAuthenticator::class)->authenticate($request);
    }
}
