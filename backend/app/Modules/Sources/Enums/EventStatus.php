<?php

namespace App\Modules\Sources\Enums;

/**
 * Avancement d'un evenement dans la chaine des agents (contrat d'echange).
 */
enum EventStatus: string
{
    case New = 'NEW';
    case Analyzed = 'ANALYZED';
    case Notified = 'NOTIFIED';
}
