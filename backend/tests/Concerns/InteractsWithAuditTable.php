<?php

namespace Tests\Concerns;

use Illuminate\Support\Facades\DB;

/**
 * Insertion de donnees de test dans le vrai journal PostgreSQL.
 *
 * Le schema audit est initialise par les scripts SQL de l'infrastructure.
 * Les lignes inserees sont annulees par le rollback de RefreshDatabase.
 */
trait InteractsWithAuditTable
{
    /**
     * Ajoute une ligne au journal de test, et renvoie son numero.
     *
     * @param  array<string, mixed>  $row  colonnes
     */
    protected function insertAuditRow(array $row = []): int
    {
        if (isset($row['details']) && is_array($row['details'])) {
            $row['details'] = json_encode(
                (object) $row['details'],
                JSON_THROW_ON_ERROR
            );
        }

        return (int) DB::table('audit.audit_logs')->insertGetId($row + [
            'actor_type' => 'SYSTEM',
            'action' => 'USER_LOGOUT',
        ]);
    }
}
