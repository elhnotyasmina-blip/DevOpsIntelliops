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
    case AiSettings = 'AI_SETTINGS';
    // Plus ecrit (regles de notification retirees le 8 decembre 2026), garde pour les lignes deja ecrites
    case NotificationRule = 'NOTIFICATION_RULE';
}
