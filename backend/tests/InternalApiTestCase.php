<?php

namespace Tests;

use Illuminate\Foundation\Application;
use Tests\Concerns\ConfiguresInternalApi;
use Tests\Concerns\InteractsWithAgents;

/**
 * Base des tests des routes internes des agents (Routes/internal.php des modules).
 *
 * L'application demarre comme le conteneur "backend-internal" (INTERNAL_API=true) :
 * seules les routes internes existent, sous /api/v1/internal, protegees par "agent.jwt".
 *
 *     class StoreEventTest extends InternalApiTestCase
 *     {
 *         public function test_...(): void
 *         {
 *             $this->actingAsAgent(['events:write'])
 *                 ->postJson('/api/v1/internal/events', [...])
 *                 ->assertCreated();
 *         }
 *     }
 */
abstract class InternalApiTestCase extends TestCase
{
    use ConfiguresInternalApi;
    use InteractsWithAgents;

    public function createApplication(): Application
    {
        $this->setInternalApi(true);

        return parent::createApplication();
    }

    protected function tearDown(): void
    {
        parent::tearDown();

        $this->setInternalApi(null);
    }
}
