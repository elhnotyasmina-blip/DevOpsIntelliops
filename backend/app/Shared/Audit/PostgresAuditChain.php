<?php

namespace App\Shared\Audit;

use Illuminate\Support\Facades\DB;

/**
 * Verification faite par PostgreSQL lui-meme : fonction audit.verify_chain()
 * (infra/postgres/init/02-audit.sql), qui recalcule chaque empreinte.
 */
class PostgresAuditChain implements AuditChain
{
    public function problems(): array
    {
        return array_map(
            fn (object $row): array => [
                'id' => (int) $row->id,
                'problem' => AuditChainProblem::fromDatabase((string) $row->problem),
            ],
            array_values(DB::select('SELECT id, problem FROM audit.verify_chain()')),
        );
    }

    public function count(): int
    {
        return DB::table('audit.audit_logs')->count();
    }
}
