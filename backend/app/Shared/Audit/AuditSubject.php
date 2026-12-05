<?php

namespace App\Shared\Audit;

/**
 * Sur quoi porte une ligne du journal d'audit (colonne "subject_type"),
 * avec son identifiant dans "subject_id". Memes noms que les objets du contrat d'echange.
 */
enum AuditSubject: string
{
    case User = 'USER';
    case Event = 'EVENT';
    case Incident = 'INCIDENT';
    case Approval = 'APPROVAL';
    case Action = 'ACTION';
    case Notification = 'NOTIFICATION';
    case Source = 'SOURCE';
    case NotificationRule = 'NOTIFICATION_RULE';
}
