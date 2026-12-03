<?php

namespace Tests\Concerns;

use Illuminate\Support\Facades\DB;

/**
 * Table audit.audit_logs dans SQLite, pour tester la LECTURE du journal (module Audit)
 * et l'ecriture de DatabaseAuditTrail. Une base en memoire est attachee sous le nom "audit".
 *
 * Table simplifiee : ni empreinte calculee, ni trigger, ni droits. Ces garanties sont
 * testees sur un vrai PostgreSQL : infra/postgres/tests/audit_test.sh ("make test-db").
 *
 * Avec RefreshDatabase :
 *  - SQLite refuse ATTACH dans une transaction : preparer la table AVANT la transaction du test ;
 *  - Laravel reutilise la meme connexion en memoire pour toute la suite : la table est attachee
 *    a CETTE connexion, une seule fois, et chaque test l'utilise dans sa transaction (annulee
 *    a la fin, lignes d'audit comprises).
 *
 *     protected function beforeRefreshingDatabase(): void
 *     {
 *         $this->prepareAuditTableForRefreshDatabase();
 *     }
 */
trait InteractsWithAuditTable
{
    protected function prepareAuditTableForRefreshDatabase(): void
    {
        // Connexion partagee par la suite (RefreshDatabase la remettrait juste apres)
        $this->restoreInMemoryDatabase();
        $this->createAuditTable();
    }

    /**
     * Rejouable : ne fait rien si la table existe deja sur cette connexion.
     */
    protected function createAuditTable(): void
    {
        $attached = collect(DB::select('PRAGMA database_list'))->contains(fn (object $db): bool => $db->name === 'audit');

        if (! $attached) {
            DB::statement("ATTACH DATABASE ':memory:' AS audit");
        }

        DB::statement("CREATE TABLE IF NOT EXISTS audit.audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S+00:00', 'now')),
            actor_type TEXT NOT NULL,
            actor_id TEXT,
            action TEXT NOT NULL,
            subject_type TEXT,
            subject_id TEXT,
            details TEXT NOT NULL DEFAULT '{}',
            ip TEXT,
            prev_hash TEXT,
            hash TEXT
        )");
    }

    /**
     * Ajoute une ligne au journal de test, et renvoie son numero.
     *
     * @param  array<string, mixed>  $row  colonnes ; occurred_at au format 'Y-m-d H:i:s+00:00'
     */
    protected function insertAuditRow(array $row = []): int
    {
        if (isset($row['details']) && is_array($row['details'])) {
            $row['details'] = json_encode((object) $row['details'], JSON_THROW_ON_ERROR);
        }

        return (int) DB::table('audit.audit_logs')->insertGetId($row + [
            'actor_type' => 'SYSTEM',
            'action' => 'USER_LOGOUT',
        ]);
    }
}
