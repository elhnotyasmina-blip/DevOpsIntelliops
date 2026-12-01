<?php

namespace Tests\Feature;

use App\Shared\Security\AgentAuthenticator;
use Tests\InternalApiTestCase;

/**
 * La base des tests des routes internes demarre bien comme le conteneur "backend-internal".
 */
class InternalApiTestCaseTest extends InternalApiTestCase
{
    public function test_application_boots_as_internal_container(): void
    {
        $this->assertTrue(config('app.internal_api'));
        $this->getJson('/api/v1/users/me')->assertNotFound();
    }

    public function test_agent_is_not_recognised_without_acting_as_agent(): void
    {
        $this->assertNull(app(AgentAuthenticator::class)->authenticate(request()));
    }
}
