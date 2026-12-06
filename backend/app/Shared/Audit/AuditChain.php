<?php

namespace App\Shared\Audit;

/**
 * Verification du chainage du journal d'audit : detecte une ligne modifiee ou supprimee.
 * Utilisee par la commande "php artisan audit:verify" et par la page du journal (module Audit).
 */
interface AuditChain
{
    /**
     * Lignes dont l'empreinte ou le chainage ne correspond plus (liste vide : journal intact).
     *
     * @return list<array{id: int, problem: AuditChainProblem}>
     */
    public function problems(): array;

    /**
     * Nombre de lignes du journal.
     */
    public function count(): int;
}
