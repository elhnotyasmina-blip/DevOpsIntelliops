<?php

namespace App\Modules\Incidents\Enums;

enum TimelineStageStatus: string
{
    case Completed = 'COMPLETED';
    // En cours, ou attend quelqu'un
    case Pending = 'PENDING';
    // Notification echouee, validation refusee ou expiree
    case Failed = 'FAILED';
    // Etape pas necessaire (aucune action sensible proposee)
    case Skipped = 'SKIPPED';
    // Pas encore arrivee
    case NotReached = 'NOT_REACHED';
}
