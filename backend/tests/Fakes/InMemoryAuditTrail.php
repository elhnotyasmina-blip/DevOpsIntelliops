<?php

namespace Tests\Fakes;

use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditTrail;
use Closure;
use PHPUnit\Framework\Assert;
use RuntimeException;

/**
 * Journal d'audit en memoire pour les tests PHP (SQLite n'a pas le schema "audit").
 * Installe pour chaque test par Tests\TestCase : $this->audit.
 *
 *     $this->audit->assertRecorded(AuditAction::UserLogout, fn (AuditRecord $r) => $r->actorId === '1');
 *     $this->audit->failNextWrites();   // simule une panne : l'action doit etre annulee
 *
 * La vraie ecriture (DatabaseAuditTrail) et les garanties de PostgreSQL sont testees
 * a part : DatabaseAuditTrailTest et infra/postgres/tests/audit_test.sh ("make test-db").
 */
class InMemoryAuditTrail extends AuditTrail
{
    /** @var list<AuditRecord> */
    private array $records = [];

    private bool $failing = false;

    protected function write(AuditRecord $record): void
    {
        if ($this->failing) {
            throw new RuntimeException("Journal d'audit indisponible (panne simulee).");
        }

        $this->records[] = $record;
    }

    public function failNextWrites(): void
    {
        $this->failing = true;
    }

    /**
     * @return list<AuditRecord>
     */
    public function records(?AuditAction $action = null): array
    {
        return array_values(array_filter(
            $this->records,
            fn (AuditRecord $record): bool => $action === null || $record->action === $action,
        ));
    }

    /**
     * Exactement une ligne de cette action, qui verifie $check si fourni. Renvoie la ligne.
     *
     * @param  (Closure(AuditRecord): bool)|null  $check
     */
    public function assertRecorded(AuditAction $action, ?Closure $check = null): AuditRecord
    {
        $records = $this->records($action);

        Assert::assertCount(1, $records, "Une ligne d'audit {$action->value} attendue, ".count($records).' trouvee(s).');

        if ($check !== null) {
            Assert::assertTrue($check($records[0]), "La ligne d'audit {$action->value} ne correspond pas.");
        }

        return $records[0];
    }

    public function assertNotRecorded(AuditAction $action): void
    {
        Assert::assertSame([], $this->records($action), "Aucune ligne d'audit {$action->value} attendue.");
    }

    public function assertNothingRecorded(): void
    {
        Assert::assertSame([], $this->records, "Aucune ligne d'audit attendue.");
    }
}
