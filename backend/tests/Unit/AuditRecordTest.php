<?php

namespace Tests\Unit;

use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Security\AgentIdentity;
use Illuminate\Http\Request;
use LogicException;
use PHPUnit\Framework\TestCase;

class AuditRecordTest extends TestCase
{
    public function test_secrets_are_masked_at_every_level(): void
    {
        $record = AuditRecord::system(AuditAction::UserLogout, details: [
            'email' => 'user@example.com',
            'password' => 'Secret123!',
            'Password_Confirmation' => 'Secret123!',
            'api_key' => 'abc',
            'context' => [
                'client_secret' => 'xyz',
                'Authorization' => 'Bearer eyJ...',
                'headers' => ['cookie' => 'session=1', 'accept' => 'application/json'],
                'access_token' => 'eyJ...',
            ],
            'items' => [['private_key' => '-----BEGIN', 'name' => 'ok']],
        ]);

        $this->assertSame([
            'email' => 'user@example.com',
            'password' => AuditRecord::MASK,
            'Password_Confirmation' => AuditRecord::MASK,
            'api_key' => AuditRecord::MASK,
            'context' => [
                'client_secret' => AuditRecord::MASK,
                'Authorization' => AuditRecord::MASK,
                'headers' => ['cookie' => AuditRecord::MASK, 'accept' => 'application/json'],
                'access_token' => AuditRecord::MASK,
            ],
            'items' => [['private_key' => AuditRecord::MASK, 'name' => 'ok']],
        ], $record->details);
    }

    public function test_a_secret_key_holding_a_list_is_masked_entirely(): void
    {
        $record = AuditRecord::system(AuditAction::UserLogout, details: ['tokens' => ['a', 'b']]);

        $this->assertSame(['tokens' => AuditRecord::MASK], $record->details);
    }

    public function test_user_record_takes_the_ip_and_stringifies_ids(): void
    {
        $request = Request::create('/', 'POST', server: ['REMOTE_ADDR' => '10.1.2.3']);

        $record = AuditRecord::user(42, AuditAction::UserLogout, $request, AuditSubject::User, 42);

        $this->assertSame(ActorType::User, $record->actorType);
        $this->assertSame('42', $record->actorId);
        $this->assertSame('42', $record->subjectId);
        $this->assertSame('10.1.2.3', $record->ip);
    }

    public function test_agent_record_uses_the_authenticated_identity_and_the_trace_id(): void
    {
        $request = Request::create('/api/v1/internal/events', 'POST', [
            'trace_id' => 'trace-123',
            'agent' => 'intelliops-orchestrator', // envoye par l'agent : jamais utilise comme acteur
        ]);
        $request->attributes->set(AgentIdentity::class, new AgentIdentity('intelliops-agent-extraction', ['events:write']));

        $record = AuditRecord::agent($request, AuditAction::AgentScopeDenied, AuditSubject::Event, 'evt-1', ['k' => 'v']);

        $this->assertSame(ActorType::Agent, $record->actorType);
        $this->assertSame('intelliops-agent-extraction', $record->actorId);
        $this->assertSame(AuditSubject::Event, $record->subjectType);
        $this->assertSame('evt-1', $record->subjectId);
        $this->assertSame(['k' => 'v', 'trace_id' => 'trace-123'], $record->details);
    }

    public function test_an_invalid_trace_id_is_ignored(): void
    {
        $identity = new AgentIdentity('intelliops-agent-extraction', []);

        foreach ([['x'], '', str_repeat('a', 101), 123] as $traceId) {
            $request = Request::create('/', 'POST', ['trace_id' => $traceId]);

            $record = AuditRecord::forAgent($identity, $request, AuditAction::AgentScopeDenied);

            $this->assertSame([], $record->details);
        }
    }

    public function test_agent_record_requires_an_authenticated_agent(): void
    {
        $this->expectException(LogicException::class);

        AuditRecord::agent(Request::create('/'), AuditAction::AgentScopeDenied);
    }
}
