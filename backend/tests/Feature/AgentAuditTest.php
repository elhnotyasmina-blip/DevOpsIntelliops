<?php

namespace Tests\Feature;

use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Security\AgentAuthenticator;
use App\Shared\Security\AgentIdentity;
use Illuminate\Http\Request;
use Tests\Fixtures\InternalApiModule\FixtureModuleServiceProvider;
use Tests\InternalApiTestCase;

/**
 * Journal d'audit du middleware "agent.jwt" (routes de test : tests/Fixtures/InternalApiModule).
 */
class AgentAuditTest extends InternalApiTestCase
{
    protected function setUp(): void
    {
        parent::setUp();

        $this->app->register(FixtureModuleServiceProvider::class);
    }

    public function test_a_known_agent_using_a_route_it_has_no_right_to_is_recorded(): void
    {
        $this->actingAsAgent(['incidents:write'], 'intelliops-agent-analysis')
            ->postJson('/api/v1/internal/fixture-events', ['trace_id' => 'trace-42'])
            ->assertForbidden();

        $record = $this->audit->assertRecorded(AuditAction::AgentScopeDenied);
        $this->assertSame(ActorType::Agent, $record->actorType);
        $this->assertSame('intelliops-agent-analysis', $record->actorId);
        $this->assertSame([
            'required_scope' => 'events:write',
            'method' => 'POST',
            'path' => '/api/v1/internal/fixture-events',
            'trace_id' => 'trace-42',
        ], $record->details);
    }

    public function test_an_unknown_caller_is_not_recorded(): void
    {
        // 401 : n'importe qui peut en provoquer des milliers, ils restent dans les logs
        $this->app->instance(AgentAuthenticator::class, new class implements AgentAuthenticator
        {
            public function authenticate(Request $request): ?AgentIdentity
            {
                return null;
            }
        });

        $this->postJson('/api/v1/internal/fixture-events')->assertUnauthorized();

        $this->audit->assertNothingRecorded();
    }

    public function test_an_allowed_message_from_a_route_without_audit_is_caught_by_the_safety_net(): void
    {
        // La route de test n'ecrit pas sa ligne (une vraie route ecrit EVENT_RECEIVED...) :
        // le filet de securite la trace, avec l'agent authentifie comme responsable
        $this->actingAsAgent(['events:write'])
            ->postJson('/api/v1/internal/fixture-events', ['trace_id' => 'trace-7'])
            ->assertOk();

        $this->audit->assertNotRecorded(AuditAction::AgentScopeDenied);
        $record = $this->audit->assertRecorded(AuditAction::HttpRequest);
        $this->assertSame(ActorType::Agent, $record->actorType);
        $this->assertSame('intelliops-agent-extraction', $record->actorId);
        $this->assertSame([
            'method' => 'POST',
            'path' => '/api/v1/internal/fixture-events',
            'route' => null,
            'status' => 200,
            'trace_id' => 'trace-7',
        ], $record->details);
    }

    public function test_no_silent_refusal_when_the_journal_is_down(): void
    {
        $this->audit->failNextWrites();

        $this->actingAsAgent(['incidents:write'], 'intelliops-agent-analysis')
            ->postJson('/api/v1/internal/fixture-events')
            ->assertServerError();
    }
}
