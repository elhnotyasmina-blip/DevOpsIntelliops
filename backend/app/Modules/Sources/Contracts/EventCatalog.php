<?php

namespace App\Modules\Sources\Contracts;

use Illuminate\Database\Query\Builder;

/**
 * Lecture des evenements et de leur source pour les autres modules (par exemple les
 * incidents : colonne "Source" et liste des evenements d'un incident), sans acceder
 * aux modeles Event et Source (frontiere Deptrac).
 */
interface EventCatalog
{
    /**
     * Types de source possibles (GITLAB, TRIVY, PROMETHEUS...).
     *
     * @return list<string>
     */
    public function sourceTypes(): array;

    /**
     * Type de la source de chaque evenement demande, par identifiant d'evenement.
     * Un identifiant inconnu est absent du resultat.
     *
     * @param  list<int>  $eventIds
     * @return array<int, string>
     */
    public function sourceTypesByEventIds(array $eventIds): array;

    /**
     * Sous-requete (une colonne : id) des evenements venant d'un type de source,
     * a utiliser dans un whereIn() : rien n'est charge en memoire.
     */
    public function eventIdsFromSourceType(string $sourceType): Builder;

    /**
     * Les evenements demandes, du plus recent au plus ancien, au plus $limit.
     *
     * @param  list<int>  $eventIds
     * @return list<EventSummary>
     */
    public function summaries(array $eventIds, int $limit): array;

    /**
     * Dates cles des evenements demandes (null si aucun n'existe).
     *
     * @param  list<int>  $eventIds
     */
    public function times(array $eventIds): ?EventTimes;
}
