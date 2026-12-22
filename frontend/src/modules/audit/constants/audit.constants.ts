import type { AuditActorRole } from '../types/audit.types';

export const AUDIT_ACTOR_TYPES = ['USER', 'AGENT', 'SYSTEM'] as const;

export const AUDIT_ACTOR_ROLES = [
  'ADMIN',
  'BACKEND',
  'FRONTEND',
  'DEVOPS',
  'SECURITY',
  'SYSADMIN',
  'AI',
] as const satisfies readonly AuditActorRole[];

export const AUDIT_SUBJECT_TYPES = [
  'USER',
  'EVENT',
  'INCIDENT',
  'APPROVAL',
  'ACTION',
  'NOTIFICATION',
  'SOURCE',
  'AI_SETTINGS',
  'NOTIFICATION_RULE',
] as const;

export const AUDIT_ACTION_GROUPS = [
  {
    label: 'Authentication & Accounts',
    actions: [
      'USER_LOGIN_SUCCEEDED',
      'USER_LOGIN_FAILED',
      'USER_LOGOUT',
      'PASSWORD_RESET_REQUESTED',
      'PASSWORD_RESET_COMPLETED',
      'PASSWORD_RESET_FAILED',
      'USER_CREATED',
      'USER_ACTIVATED',
      'USER_INVITATION_RESENT',
      'USER_INVITATION_CANCELLED',
      'USER_UPDATED',
      'USER_ROLE_CHANGED',
      'USER_DEACTIVATED',
      'USER_REACTIVATED',
      'USER_PASSWORD_RESET_REQUESTED',
      'USER_ACTIVITY_VIEWED',
      'USERS_EXPORTED',
      'PROFILE_UPDATED',
      'PASSWORD_CHANGED',
      'PASSWORD_CHANGE_FAILED',
    ],
  },
  {
    label: 'Sources & Integrations',
    actions: [
      'SOURCE_CREATED',
      'SOURCE_UPDATED',
      'SOURCE_DELETED',
    ],
  },
  {
    label: 'Incident Management',
    actions: ['INCIDENT_STATUS_CHANGED'],
  },
  {
    label: 'Human Approvals',
    actions: ['APPROVAL_DECIDED'],
  },
  {
    label: 'AI & Agents',
    actions: [
      'LLM_PROVIDER_CHANGED',
      'LLM_PROVIDER_CHANGE_FAILED',
      'LLM_CONNECTION_TESTED',
      'AGENT_SCOPE_DENIED',
    ],
  },
  {
    label: 'System',
    actions: ['HTTP_REQUEST'],
  },
  {
    label: 'Legacy Notification Rules',
    actions: [
      'NOTIFICATION_RULE_CREATED',
      'NOTIFICATION_RULE_UPDATED',
      'NOTIFICATION_RULE_DELETED',
    ],
  },
] as const;

export const AUDIT_PAGE_SIZES = [10, 25, 50, 100] as const;

export const DEFAULT_AUDIT_PAGE_SIZE = 50;

export const AUDIT_PROBLEM_LABELS: Record<string, string> = {
  CONTENT_MODIFIED: 'Record content has been modified',
  CHAIN_BROKEN: 'Audit chain has been broken',
};

export function formatAuditLabel(value: string): string {
  return value
    .toLowerCase()
    .replaceAll('_', ' ')
    .replace(/^./, (character) => character.toUpperCase());
}
