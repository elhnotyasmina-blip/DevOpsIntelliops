<?php

namespace Tests\Fakes;

use App\Shared\Audit\AuditChain;
use App\Shared\Audit\AuditChainProblem;

/**
 * Resultat de verification du journal choisi par le test (la vraie verification,
 * audit.verify_chain(), est testee sur PostgreSQL : infra/postgres/tests/audit_test.sh).
 */
class FakeAuditChain implements AuditChain
{
    /**
     * @param  list<array{id: int, problem: AuditChainProblem}>  $problems
     */
    public function __construct(
        private readonly array $problems = [],
        private readonly int $count = 0,
    ) {}

    public function problems(): array
    {
        return $this->problems;
    }

    public function count(): int
    {
        return $this->count;
    }
}
