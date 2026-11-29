<?php

namespace App\Shared\Enums;

/**
 * Criticite commune aux evenements, incidents et regles de notification (contrat d'echange).
 */
enum Severity: string
{
    // Signal purement informatif, utile au filtrage de l'agent 2
    case Info = 'INFO';
    case Low = 'LOW';
    case Medium = 'MEDIUM';
    case High = 'HIGH';
    case Critical = 'CRITICAL';

    /**
     * Rang numerique, pour comparer deux criticites.
     */
    public function rank(): int
    {
        return match ($this) {
            self::Info => 0,
            self::Low => 1,
            self::Medium => 2,
            self::High => 3,
            self::Critical => 4,
        };
    }

    public function isAtLeast(self $other): bool
    {
        return $this->rank() >= $other->rank();
    }

    /**
     * Criticites possibles pour un incident : a partir de LOW.
     * Un incident a ete retenu par les regles ou le LLM, c'est donc un vrai probleme ;
     * INFO ne sert qu'aux evenements (filtrage de l'agent 2).
     *
     * @return list<self>
     */
    public static function forIncident(): array
    {
        return array_values(array_filter(
            self::cases(),
            fn (self $severity) => $severity !== self::Info,
        ));
    }
}
