<?php

namespace Tests\Feature;

use App\Shared\Audit\AuditChain;
use App\Shared\Audit\AuditChainProblem;
use Illuminate\Support\Facades\Log;
use Tests\Fakes\FakeAuditChain;
use Tests\TestCase;

/**
 * La commande "audit:verify". La detection elle-meme (audit.verify_chain) est testee
 * sur PostgreSQL : infra/postgres/tests/audit_test.sh.
 */
class VerifyAuditChainCommandTest extends TestCase
{
    public function test_an_intact_journal_succeeds(): void
    {
        $this->app->instance(AuditChain::class, new FakeAuditChain([], 12));
        Log::spy();

        $this->artisan('audit:verify')
            ->expectsOutput("Journal d'audit intact (12 lignes).")
            ->assertSuccessful();

        Log::shouldNotHaveReceived('critical');
    }

    public function test_an_altered_journal_fails_and_raises_a_critical_log(): void
    {
        $this->app->instance(AuditChain::class, new FakeAuditChain([
            ['id' => 3, 'problem' => AuditChainProblem::ContentModified],
            ['id' => 5, 'problem' => AuditChainProblem::ChainBroken],
        ], 12));
        Log::spy();

        $this->artisan('audit:verify')
            ->expectsOutput('Ligne 3 : contenu modifie')
            ->expectsOutput('Ligne 5 : chainage rompu')
            ->expectsOutput("Journal d'audit ALTERE : 2 ligne(s) en cause.")
            ->assertFailed();

        Log::shouldHaveReceived('critical')->once()->with("Journal d'audit altere", ['lignes' => [
            ['id' => 3, 'problem' => 'CONTENT_MODIFIED'],
            ['id' => 5, 'problem' => 'CHAIN_BROKEN'],
        ]]);
    }

    public function test_database_messages_are_mapped_to_problem_codes(): void
    {
        $this->assertSame(AuditChainProblem::ContentModified, AuditChainProblem::fromDatabase('contenu modifie'));
        $this->assertSame(AuditChainProblem::ChainBroken, AuditChainProblem::fromDatabase('chainage rompu'));
    }
}
