<?php

namespace App\Modules\Incidents\Enums;

/**
 * Statut de traitement d'un incident. Les agents creent l'incident (OPEN) ; seuls les
 * humains changent ensuite son statut (contrat d'echange, section 6) :
 *
 *   OPEN ──► ACKNOWLEDGED ──► RESOLVED ──► CLOSED (definitif)
 *     └──────────────────────────┘ ▲  │
 *               (resolu directement)  └──► OPEN (rouvrir)
 */
enum IncidentStatus: string
{
    case Open = 'OPEN';
    case Acknowledged = 'ACKNOWLEDGED';
    case Resolved = 'RESOLVED';
    case Closed = 'CLOSED';

    /**
     * Statuts vers lesquels un humain peut faire passer l'incident.
     *
     * @return list<self>
     */
    public function allowedTransitions(): array
    {
        return match ($this) {
            self::Open => [self::Acknowledged, self::Resolved],
            self::Acknowledged => [self::Resolved],
            self::Resolved => [self::Closed, self::Open],
            self::Closed => [],
        };
    }

    public function canBecome(self $next): bool
    {
        return in_array($next, $this->allowedTransitions(), true);
    }

    /**
     * Onglet "Open" (en cours) ; les autres statuts sont dans l'onglet "Closed".
     *
     * @return list<self>
     */
    public static function active(): array
    {
        return [self::Open, self::Acknowledged];
    }

    /**
     * @return list<self>
     */
    public static function finished(): array
    {
        return [self::Resolved, self::Closed];
    }
}
