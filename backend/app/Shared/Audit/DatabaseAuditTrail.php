<?php

namespace App\Shared\Audit;

use Illuminate\Support\Facades\DB;

/**
 * Ecrit dans le journal d'audit non modifiable : table audit.audit_logs,
 * creee par infra/postgres/init/02-audit.sql (pas par une migration Laravel).
 *
 * Le role PostgreSQL "backend" peut seulement ajouter et lire. Le numero, la date,
 * l'empreinte et le chainage sont calcules par PostgreSQL, jamais par l'application.
 */
class DatabaseAuditTrail extends AuditTrail
{
    protected function write(AuditRecord $record): void
    {
        DB::table('audit.audit_logs')->insert([
            'actor_type' => $record->actorType->value,
            'actor_id' => $record->actorId,
            'action' => $record->action->value,
            'subject_type' => $record->subjectType?->value,
            'subject_id' => $record->subjectId,
            'details' => json_encode((object) $record->details, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
            'ip' => $record->ip,
        ]);
    }
}
