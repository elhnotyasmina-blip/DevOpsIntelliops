<?php

namespace App\Shared\Audit;

/**
 * Journal d'audit : "Tout tracer" (garde-fou du sujet).
 *
 * Regle : pas d'action sans trace. Si l'ecriture echoue, l'exception remonte et
 * l'action est annulee. Ecrire la ligne DANS la meme transaction que l'action :
 *
 *     DB::transaction(function () use ($audit, $request) {
 *         $incident = Incident::create([...]);
 *         $audit->record(AuditRecord::agent($request, AuditAction::..., AuditSubject::Incident, $incident->id));
 *     });
 *
 * Le journal retient si la requete en cours a deja ecrit une ligne : le filet de securite
 * (middleware RecordUnauditedRequests) n'ecrit sa ligne HTTP_REQUEST que si rien ne l'a ete.
 *
 * En production : DatabaseAuditTrail (table audit.audit_logs, non modifiable).
 * Dans les tests PHP : Tests\Fakes\InMemoryAuditTrail (voir Tests\TestCase).
 */
abstract class AuditTrail
{
    private bool $recordedInRequest = false;

    final public function record(AuditRecord $record): void
    {
        $this->write($record);
        $this->recordedInRequest = true;
    }

    /**
     * Debut d'une requete HTTP : rien n'a encore ete ecrit pour elle.
     */
    final public function startRequest(): void
    {
        $this->recordedInRequest = false;
    }

    /**
     * La requete en cours a-t-elle deja ecrit au moins une ligne ?
     */
    final public function hasRecordedInRequest(): bool
    {
        return $this->recordedInRequest;
    }

    abstract protected function write(AuditRecord $record): void;
}
