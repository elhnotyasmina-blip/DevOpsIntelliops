<?php

namespace App\Modules\Sources\Contracts;

use DateTimeInterface;

/**
 * Dates cles des evenements d'un incident, pour sa chronologie : premier evenement
 * survenu, collecte par l'agent 1, puis enregistre par le backend.
 */
final readonly class EventTimes
{
    public function __construct(
        public int $count,
        public DateTimeInterface $firstOccurredAt,
        public DateTimeInterface $firstCollectedAt,
        public DateTimeInterface $firstRecordedAt,
    ) {}
}
