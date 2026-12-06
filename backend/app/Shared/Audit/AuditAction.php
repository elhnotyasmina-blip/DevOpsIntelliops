<?php

namespace App\Shared\Audit;

/**
 * Ce qui est trace dans le journal d'audit (colonne "action").
 *
 * Seulement les actions qui existent dans le code. Une nouvelle fonctionnalite ajoute
 * son action ici, avec un nom deja prevu dans docs/architecture/audit.md si possible.
 * Une valeur deja ecrite dans le journal ne change jamais (lignes non modifiables).
 */
enum AuditAction: string
{
    // Utilisateurs (module Users)
    case UserLoginSucceeded = 'USER_LOGIN_SUCCEEDED';
    case UserLoginFailed = 'USER_LOGIN_FAILED';
    case UserLogout = 'USER_LOGOUT';
    case PasswordResetRequested = 'PASSWORD_RESET_REQUESTED';
    case PasswordResetCompleted = 'PASSWORD_RESET_COMPLETED';
    case PasswordResetFailed = 'PASSWORD_RESET_FAILED';

    // Mon compte (module Users) : l'utilisateur modifie son propre profil
    case ProfileUpdated = 'PROFILE_UPDATED';
    case PasswordChanged = 'PASSWORD_CHANGED';
    case PasswordChangeFailed = 'PASSWORD_CHANGE_FAILED';

    // Parametres de la plateforme (administrateur) : sources et regles de notification
    case SourceCreated = 'SOURCE_CREATED';
    case SourceUpdated = 'SOURCE_UPDATED';
    case SourceDeleted = 'SOURCE_DELETED';
    case NotificationRuleCreated = 'NOTIFICATION_RULE_CREATED';
    case NotificationRuleUpdated = 'NOTIFICATION_RULE_UPDATED';
    case NotificationRuleDeleted = 'NOTIFICATION_RULE_DELETED';

    // Agents (routes internes)
    case AgentScopeDenied = 'AGENT_SCOPE_DENIED';

    // Journal d'audit (module Audit) : l'administrateur consulte le journal (une ligne par recherche)
    case AuditViewed = 'AUDIT_VIEWED';

    // Filet de securite (RecordUnauditedRequests) : requete qui modifie quelque chose
    // sans avoir ecrit sa propre ligne. Une telle ligne signale une route a completer.
    case HttpRequest = 'HTTP_REQUEST';
}
