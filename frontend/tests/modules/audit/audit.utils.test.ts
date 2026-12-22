import { describe, expect, it } from 'vitest';

import type { AuditLog } from '../../../src/modules/audit/types/audit.types';

import {
  formatAuditValue,
  getAuditActorName,
  getAuditSummary,
  getAuditDetailFields,
} from '../../../src/modules/audit/utils/audit.utils';

function makeAuditLog(overrides: Partial<AuditLog> = {}): AuditLog {
  return {
    id: 30,
    occurred_at: '2026-12-13T17:24:52Z',
    actor: {
      type: 'USER',
      id: '2',
      name: 'Admin',
      email: 'admin@intelliops.local',
      role: 'ADMIN',
    },
    action: 'USER_LOGIN_SUCCEEDED',
    subject: {
      type: 'USER',
      id: '2',
    },
    details: {},
    ip: '172.21.0.3',
    ...overrides,
  };
}

describe('formatAuditValue', () => {
  it.each([null, undefined, ''])('formats a missing value (%s)', (value) => {
    expect(formatAuditValue(value)).toBe('—');
  });

  it.each([
    [true, 'Yes'],
    [false, 'No'],
    [0, '0'],
    [42, '42'],
    ['GitLab', 'GitLab'],
  ])('formats %s as %s', (value, expected) => {
    expect(formatAuditValue(value)).toBe(expected);
  });

  it('preserves structured details as formatted JSON', () => {
    const value = { before: 'DEVOPS', after: 'SECURITY' };

    expect(formatAuditValue(value)).toBe(JSON.stringify(value, null, 2));
  });
});

describe('getAuditActorName', () => {
  it('uses the actor name when available', () => {
    expect(getAuditActorName(makeAuditLog().actor)).toBe('Admin');
  });

  it('falls back to the user ID when the name is unavailable', () => {
    expect(
      getAuditActorName({
        type: 'USER',
        id: '7',
        name: null,
        email: null,
        role: null,
      }),
    ).toBe('User #7');
  });

  it('identifies unauthenticated users', () => {
    expect(
      getAuditActorName({
        type: 'USER',
        id: null,
        name: null,
        email: null,
        role: null,
      }),
    ).toBe('Unauthenticated user');
  });

  it('identifies agents by their ID', () => {
    expect(
      getAuditActorName({
        type: 'AGENT',
        id: 'intelliops-agent-analysis',
        name: null,
        email: null,
        role: null,
      }),
    ).toBe('intelliops-agent-analysis');
  });

  it('handles agents without an ID', () => {
    expect(
      getAuditActorName({
        type: 'AGENT',
        id: null,
        name: null,
        email: null,
        role: null,
      }),
    ).toBe('Unknown agent');
  });

  it('identifies system actors', () => {
    expect(
      getAuditActorName({
        type: 'SYSTEM',
        id: null,
        name: null,
        email: null,
        role: null,
      }),
    ).toBe('System');
  });
});

describe('getAuditSummary', () => {
  const cases: {
    action: string;
    details: Record<string, unknown>;
    expected: string;
  }[] = [
    {
      action: 'USER_LOGIN_SUCCEEDED',
      details: {},
      expected: 'Successful authentication',
    },
    {
      action: 'USER_LOGIN_FAILED',
      details: { email: 'devops@intelliops.local' },
      expected: 'Failed login: devops@intelliops.local',
    },
    {
      action: 'USER_LOGIN_FAILED',
      details: {},
      expected: 'Authentication failed',
    },
    {
      action: 'USER_CREATED',
      details: { email: 'new@intelliops.local' },
      expected: 'User invited: new@intelliops.local',
    },
    {
      action: 'USER_CREATED',
      details: {},
      expected: 'New user invited',
    },
    {
      action: 'USER_LOGOUT',
      details: {},
      expected: 'Session ended',
    },
    {
      action: 'USER_ROLE_CHANGED',
      details: { previous_role: 'DEVOPS', role: 'SECURITY' },
      expected: 'Role changed · User #2',
    },
    {
      action: 'USER_UPDATED',
      details: {},
      expected: 'Account updated · User #2',
    },
    {
      action: 'SOURCE_CREATED',
      details: { name: 'GitLab' },
      expected: 'Source added: GitLab',
    },
    {
      action: 'SOURCE_CREATED',
      details: {},
      expected: 'New source added',
    },
    {
      action: 'SOURCE_DELETED',
      details: { name: 'Trivy' },
      expected: 'Source removed: Trivy',
    },
    {
      action: 'APPROVAL_DECIDED',
      details: { incident_id: 15 },
      expected: 'Decision recorded · Incident #15',
    },
    {
      action: 'LLM_PROVIDER_CHANGED',
      details: {},
      expected: 'LLM provider updated',
    },
    {
      action: 'LLM_PROVIDER_CHANGE_FAILED',
      details: {},
      expected: 'LLM provider update failed',
    },
    {
      action: 'LLM_CONNECTION_TESTED',
      details: { status: 'OK' },
      expected: 'Connection test · OK',
    },
    {
      action: 'AGENT_SCOPE_DENIED',
      details: { required_scope: 'events:write' },
      expected: 'Permission denied · events:write',
    },
    {
      action: 'AUDIT_VIEWED',
      details: { filters: {} },
      expected: 'Audit history consulted',
    },
    {
      action: 'AUDIT_VIEWED',
      details: { log_id: 25 },
      expected: 'Audit record #25 viewed',
    },
    {
      action: 'HTTP_REQUEST',
      details: { method: 'POST', path: '/api/v1/example' },
      expected: 'POST /api/v1/example',
    },
    {
      action: 'HTTP_REQUEST',
      details: {},
      expected: 'HTTP request recorded',
    },
  ];

  it.each(cases)('generates a readable summary for $action', ({ action, details, expected }) => {
    expect(getAuditSummary(makeAuditLog({ action, details }))).toBe(expected);
  });

  it('identifies the affected source when its name is unavailable', () => {
    expect(
      getAuditSummary(
        makeAuditLog({
          action: 'SOURCE_UPDATED',
          subject: { type: 'SOURCE', id: '4' },
        }),
      ),
    ).toBe('Source configuration updated · Source #4');
  });

  it('handles an unrecognized action without a subject', () => {
    expect(
      getAuditSummary(
        makeAuditLog({
          action: 'UNKNOWN_ACTION',
          subject: null,
        }),
      ),
    ).toBe('Unknown action');
  });
});

describe('getAuditDetailFields', () => {
  it('provides readable labels for user invitation details', () => {
    const result = getAuditDetailFields(
      makeAuditLog({
        action: 'USER_CREATED',
        details: {
          email: 'new@intelliops.local',
          role: 'DEVOPS',
          status: 'PENDING',
        },
      }),
    );

    expect(result).toEqual([
      { label: 'Email', value: 'new@intelliops.local' },
      { label: 'Role', value: 'DEVOPS' },
      { label: 'Status', value: 'PENDING' },
    ]);
  });

  it('preserves false and zero while excluding null values', () => {
    const result = getAuditDetailFields(
      makeAuditLog({
        details: {
          is_active: false,
          latency_ms: 0,
          email: null,
          name: undefined,
        },
      }),
    );

    expect(result).toEqual([
      { label: 'Activation status', value: 'No' },
      { label: 'Latency (ms)', value: '0' },
    ]);
  });

  it('preserves previous and new configuration values', () => {
    const before = { llm_provider: 'provider-a' };
    const after = { llm_provider: 'provider-b' };

    const result = getAuditDetailFields(
      makeAuditLog({
        action: 'LLM_PROVIDER_CHANGED',
        details: { before, after },
      }),
    );

    expect(result).toEqual([
      {
        label: 'Previous values',
        value: JSON.stringify(before, null, 2),
      },
      {
        label: 'New values',
        value: JSON.stringify(after, null, 2),
      },
    ]);
  });

  it('formats additional backend fields without losing information', () => {
    expect(
      getAuditDetailFields(
        makeAuditLog({
          details: { previous_status: 'ACTIVE' },
        }),
      ),
    ).toEqual([{ label: 'Previous status', value: 'ACTIVE' }]);
  });

  it('handles events without additional details', () => {
    expect(getAuditDetailFields(makeAuditLog())).toEqual([]);
  });
});

describe('New audit metadata', () => {
  it('falls back to email when the user name is missing', () => {
    expect(getAuditActorName({ ...makeAuditLog().actor, name: null })).toBe(
      'admin@intelliops.local',
    );
  });
  it('summarizes an incident status transition', () => {
    expect(
      getAuditSummary(
        makeAuditLog({
          action: 'INCIDENT_STATUS_CHANGED',
          details: { previous_status: 'OPEN', new_status: 'RESOLVED' },
        }),
      ),
    ).toBe('Incident status changed · Open → Resolved');
  });
  it('handles a missing incident status', () => {
    expect(
      getAuditSummary(
        makeAuditLog({ action: 'INCIDENT_STATUS_CHANGED', details: { previous_status: 'OPEN' } }),
      ),
    ).toBe('Incident status changed');
  });
  it('labels incident transition details', () => {
    expect(
      getAuditDetailFields(
        makeAuditLog({
          details: { incident_type: 'SECURITY', previous_status: 'OPEN', new_status: 'RESOLVED' },
        }),
      ),
    ).toEqual([
      { label: 'Incident type', value: 'SECURITY' },
      { label: 'Previous status', value: 'OPEN' },
      { label: 'New status', value: 'RESOLVED' },
    ]);
  });
});
