import { formatAuditLabel } from '../constants/audit.constants';
import type { AuditActor, AuditLog } from '../types/audit.types';

export interface AuditDetailField {
  label: string;
  value: string;
}

export function formatAuditValue(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '—';
  }

  if (typeof value === 'boolean') {
    return value ? 'Yes' : 'No';
  }

  if (typeof value === 'object') {
    return JSON.stringify(value, null, 2);
  }

  return String(value);
}

export function getAuditActorName(actor: AuditActor): string {
  if (actor.name) {
    return actor.name;
  }

  switch (actor.type) {
    case 'USER':
      return actor.email ||
        (actor.id ? `User #${actor.id}` : 'Unauthenticated user');

    case 'AGENT':
      return actor.id ?? 'Unknown agent';

    case 'SYSTEM':
      return 'System';

    default:
      return actor.id ?? formatAuditLabel(actor.type);
  }
}

function getString(value: unknown): string | undefined {
  return typeof value === 'string' && value.trim()
    ? value
    : undefined;
}

function getSubjectLabel(log: AuditLog): string {
  if (!log.subject) {
    return '—';
  }

  const type = formatAuditLabel(log.subject.type);

  return log.subject.id ? `${type} #${log.subject.id}` : type;
}

export function getAuditSummary(log: AuditLog): string {
  const { details, action } = log;
  const email = getString(details.email);
  const name = getString(details.name);

  switch (action) {
    case 'USER_CREATED':
      return email
        ? `User invited: ${email}`
        : 'New user invited';

    case 'USER_LOGIN_SUCCEEDED':
      return 'Successful authentication';

    case 'USER_LOGIN_FAILED':
      return email
        ? `Failed login: ${email}`
        : 'Authentication failed';

    case 'USER_LOGOUT':
      return 'Session ended';

    case 'USER_ROLE_CHANGED':
      return `Role changed · ${getSubjectLabel(log)}`;

    case 'USER_UPDATED':
      return `Account updated · ${getSubjectLabel(log)}`;

    case 'SOURCE_CREATED':
      return name
        ? `Source added: ${name}`
        : 'New source added';

    case 'SOURCE_UPDATED':
      return `Source configuration updated · ${getSubjectLabel(log)}`;

    case 'SOURCE_DELETED':
      return name
        ? `Source removed: ${name}`
        : 'Source removed';

    case 'INCIDENT_STATUS_CHANGED': {
      const previousStatus = getString(details.previous_status);
      const newStatus = getString(details.new_status);

      if (previousStatus && newStatus) {
        return `Incident status changed · ${formatAuditLabel(previousStatus)} → ${formatAuditLabel(newStatus)}`;
      }

      return 'Incident status changed';
    }

    case 'APPROVAL_DECIDED':
      return details.incident_id != null
        ? `Decision recorded · Incident #${formatAuditValue(details.incident_id)}`
        : 'Approval decision recorded';

    case 'LLM_PROVIDER_CHANGED':
      return 'LLM provider updated';

    case 'LLM_PROVIDER_CHANGE_FAILED':
      return 'LLM provider update failed';

    case 'LLM_CONNECTION_TESTED':
      return details.status != null
        ? `Connection test · ${formatAuditValue(details.status)}`
        : 'LLM connection tested';

    case 'AGENT_SCOPE_DENIED':
      return details.required_scope != null
        ? `Permission denied · ${formatAuditValue(details.required_scope)}`
        : 'Agent permission denied';

    case 'AUDIT_VIEWED':
      return details.log_id != null
        ? `Audit record #${formatAuditValue(details.log_id)} viewed`
        : 'Audit history consulted';

    case 'HTTP_REQUEST':
      return (
        [details.method, details.path]
          .filter((value) => typeof value === 'string')
          .join(' ') || 'HTTP request recorded'
      );

    default:
      return getSubjectLabel(log) !== '—'
        ? getSubjectLabel(log)
        : formatAuditLabel(action);
  }
}

const DETAIL_LABELS: Record<string, string> = {
  email: 'Email',
  name: 'Name',
  role: 'Role',
  status: 'Status',
  type: 'Type',
  is_active: 'Activation status',
  incident_id: 'Incident ID',
  incident_type: 'Incident type',
  previous_status: 'Previous status',
  new_status: 'New status',
  approval_id: 'Approval ID',
  required_scope: 'Required permission',
  method: 'HTTP method',
  path: 'API endpoint',
  reason: 'Reason',
  latency_ms: 'Latency (ms)',
  provider: 'LLM provider',
  before: 'Previous values',
  after: 'New values',
  changes: 'Changes',
  filters: 'Applied filters',
  log_id: 'Audit record ID',
  trace_id: 'Trace ID',
};

export function getAuditDetailFields(log: AuditLog): AuditDetailField[] {
  return Object.entries(log.details)
    .filter(([, value]) => value !== null && value !== undefined)
    .map(([key, value]) => ({
      label: DETAIL_LABELS[key] ?? formatAuditLabel(key),
      value: formatAuditValue(value),
    }));
}
