<?php

namespace App\Modules\Sources\Contracts;

use DateTimeInterface;

/**
 * Ce qu'un autre module peut afficher d'un evenement (par exemple dans le detail d'un
 * incident), sans acceder au modele Event (frontiere Deptrac). Valeurs d'enum en texte.
 */
final readonly class EventSummary
{
    public function __construct(
        public int $id,
        public DateTimeInterface $occurredAt,
        public string $sourceType,
        public string $sourceName,
        public string $eventType,
        public string $severity,
        public string $component,
        public string $message,
    ) {}
}
