<?php

namespace App\Modules\Notifications\Enums;

/**
 * Resultat d'un envoi de l'agent 3.
 * FALLBACK_SENT : incident CRITICAL, le canal prevu a echoue et l'agent 3 a envoye par son
 * canal de secours (regle technique de l'agent, pas un reglage de l'administrateur).
 */
enum NotificationStatus: string
{
    case Pending = 'PENDING';
    case Sent = 'SENT';
    case FallbackSent = 'FALLBACK_SENT';
    case Failed = 'FAILED';
}
