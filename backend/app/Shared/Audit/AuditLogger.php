<?php

namespace App\Shared\Audit;

use Illuminate\Support\Facades\DB;

/**
 * Ecrit dans le journal d'audit non modifiable (schema "audit", cree par infra/postgres/init).
 * L'empreinte et le chainage sont calcules par PostgreSQL ; l'application ne peut qu'ajouter.
 * Ne jamais mettre de secret dans $details (garde-fou "Masquer les secrets").
 */
class AuditLogger
{
    /**
     * @param  array<string, mixed>  $details
     */
    public function record(
        ActorType $actorType,
        ?string $actorId,
        string $action,
        ?string $subjectType = null,
        ?string $subjectId = null,
        array $details = [],
        ?string $ip = null,
    ): void {
        DB::table('audit.audit_logs')->insert([
            'actor_type' => $actorType->value,
            'actor_id' => $actorId,
            'action' => $action,
            'subject_type' => $subjectType,
            'subject_id' => $subjectId,
            'details' => json_encode($details, JSON_THROW_ON_ERROR),
            'ip' => $ip,
        ]);
    }
}
