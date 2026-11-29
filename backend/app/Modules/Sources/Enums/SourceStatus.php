<?php

namespace App\Modules\Sources\Enums;

/**
 * Etat signale par la source elle-meme (champ source_status du contrat d'echange).
 * A ne pas confondre avec EventStatus, l'avancement du traitement dans IntelliOps.
 */
enum SourceStatus: string
{
    case New = 'NEW';
    // Alerte en cours (Prometheus/Alertmanager)
    case Firing = 'FIRING';
    // La source signale que le probleme a disparu
    case Resolved = 'RESOLVED';
}
