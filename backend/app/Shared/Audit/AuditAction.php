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
    case UserCreated = 'USER_CREATED';
    case UserActivated = 'USER_ACTIVATED';
    case UserInvitationResent = 'USER_INVITATION_RESENT';
    case UserInvitationCancelled = 'USER_INVITATION_CANCELLED';
    case UserUpdated = 'USER_UPDATED';
    case UserRoleChanged = 'USER_ROLE_CHANGED';
    case UserDeactivated = 'USER_DEACTIVATED';
    case UserReactivated = 'USER_REACTIVATED';
    case UserPasswordResetRequested = 'USER_PASSWORD_RESET_REQUESTED';
    case UserActivityViewed = 'USER_ACTIVITY_VIEWED';
    case UsersExported = 'USERS_EXPORTED';

    // Mon compte (module Users) : l'utilisateur modifie son propre profil
    case ProfileUpdated = 'PROFILE_UPDATED';
    case PasswordChanged = 'PASSWORD_CHANGED';
    case PasswordChangeFailed = 'PASSWORD_CHANGE_FAILED';

    // Parametres de la plateforme (administrateur) : sources
    case SourceCreated = 'SOURCE_CREATED';
    case SourceUpdated = 'SOURCE_UPDATED';
    case SourceDeleted = 'SOURCE_DELETED';

    // Plus ecrites : regles de notification retirees le 8 decembre 2026 (l'agent 3 choisit
    // lui-meme ses canaux). Gardees pour lire et filtrer les lignes deja ecrites.
    case NotificationRuleCreated = 'NOTIFICATION_RULE_CREATED';
    case NotificationRuleUpdated = 'NOTIFICATION_RULE_UPDATED';
    case NotificationRuleDeleted = 'NOTIFICATION_RULE_DELETED';

    // Validation humaine (module Incidents)
    case ApprovalDecided = 'APPROVAL_DECIDED';

    // Incidents : un humain change le statut (pris en charge, resolu, clos, rouvert)
    case IncidentStatusChanged = 'INCIDENT_STATUS_CHANGED';

    // Parametres IA (module Agents) : l'administrateur choisit le fournisseur du LLM
    // (echec : mot de passe incorrect ou fournisseur pas pret) et teste la connexion au LLM
    case LlmProviderChanged = 'LLM_PROVIDER_CHANGED';
    case LlmProviderChangeFailed = 'LLM_PROVIDER_CHANGE_FAILED';
    case LlmConnectionTested = 'LLM_CONNECTION_TESTED';

    // Agents (routes internes)
    case AgentScopeDenied = 'AGENT_SCOPE_DENIED';

    // Journal d'audit (module Audit) : l'administrateur consulte le journal (une ligne par recherche)
    case AuditViewed = 'AUDIT_VIEWED';

    // Filet de securite (RecordUnauditedRequests) : requete qui modifie quelque chose
    // sans avoir ecrit sa propre ligne. Une telle ligne signale une route a completer.
    case HttpRequest = 'HTTP_REQUEST';
}
