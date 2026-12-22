import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';

import { auditService } from '../../../src/modules/audit/services/auditService';
import type {
  AuditLog,
  AuditIntegrityResponse,
} from '../../../src/modules/audit/types/audit.types';

const record: AuditLog = {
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
};

const integrity: AuditIntegrityResponse = {
  status: 'INTACT',
  checked_rows: 60,
  checked_at: '2026-12-13T19:38:43Z',
  problems: [],
};

const server = setupServer(
  http.get('*/api/v1/audit/logs', () =>
    HttpResponse.json({
      data: [record],
      meta: {
        per_page: 10,
        next_cursor: 'next-cursor',
        prev_cursor: null,
      },
    }),
  ),

  http.get('*/api/v1/audit/logs/:id', ({ params }) =>
    HttpResponse.json({
      data: { ...record, id: Number(params.id) },
    }),
  ),

  http.get('*/api/v1/audit/verify', () => HttpResponse.json(integrity)),
);

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('auditService.list', () => {
  it('returns audit records and cursor pagination metadata', async () => {
    const result = await auditService.list({ per_page: 10 });

    expect(result.data).toEqual([record]);
    expect(result.meta).toEqual({
      per_page: 10,
      next_cursor: 'next-cursor',
      prev_cursor: null,
    });
  });

  it('sends the exact filters supported by the backend', async () => {
    let query: Record<string, string> = {};

    server.use(
      http.get('*/api/v1/audit/logs', ({ request }) => {
        query = Object.fromEntries(new URL(request.url).searchParams);

        return HttpResponse.json({
          data: [],
          meta: {
            per_page: 25,
            next_cursor: null,
            prev_cursor: null,
          },
        });
      }),
    );

    await auditService.list({
      action: 'USER_LOGIN_SUCCEEDED',
      actor_type: 'USER',
      actor_id: '2',
      subject_type: 'USER',
      subject_id: '2',
      trace_id: 'trace-42',
      from: '2026-12-01T00:00:00Z',
      to: '2026-12-13T23:59:59Z',
      per_page: 25,
    });

    expect(query).toEqual({
      action: 'USER_LOGIN_SUCCEEDED',
      actor_type: 'USER',
      actor_id: '2',
      subject_type: 'USER',
      subject_id: '2',
      trace_id: 'trace-42',
      from: '2026-12-01T00:00:00Z',
      to: '2026-12-13T23:59:59Z',
      per_page: '25',
    });
  });

  it('preserves the pagination cursor and active filters', async () => {
    let query: Record<string, string> = {};

    server.use(
      http.get('*/api/v1/audit/logs', ({ request }) => {
        query = Object.fromEntries(new URL(request.url).searchParams);

        return HttpResponse.json({
          data: [],
          meta: {
            per_page: 10,
            next_cursor: null,
            prev_cursor: 'previous-cursor',
          },
        });
      }),
    );

    const result = await auditService.list({
      cursor: 'next-cursor',
      per_page: 10,
      actor_type: 'USER',
    });

    expect(query).toEqual({
      cursor: 'next-cursor',
      per_page: '10',
      actor_type: 'USER',
    });

    expect(result.meta.prev_cursor).toBe('previous-cursor');
  });

  it('supports an empty audit history', async () => {
    server.use(
      http.get('*/api/v1/audit/logs', () =>
        HttpResponse.json({
          data: [],
          meta: {
            per_page: 10,
            next_cursor: null,
            prev_cursor: null,
          },
        }),
      ),
    );

    const result = await auditService.list();

    expect(result.data).toEqual([]);
    expect(result.meta.next_cursor).toBeNull();
  });

  it.each([401, 403, 422, 500])('propagates HTTP %s errors', async (status) => {
    server.use(
      http.get('*/api/v1/audit/logs', () =>
        HttpResponse.json({ message: 'Request failed' }, { status }),
      ),
    );

    await expect(auditService.list()).rejects.toMatchObject({
      response: { status },
    });
  });
});

describe('auditService.getById', () => {
  it('returns the requested audit record without the response wrapper', async () => {
    const result = await auditService.getById(42);

    expect(result).toEqual({ ...record, id: 42 });
  });

  it('propagates a missing record error', async () => {
    server.use(
      http.get('*/api/v1/audit/logs/:id', () =>
        HttpResponse.json({ message: 'Not found' }, { status: 404 }),
      ),
    );

    await expect(auditService.getById(999)).rejects.toMatchObject({
      response: { status: 404 },
    });
  });
});

describe('auditService.verifyIntegrity', () => {
  it('returns a successful integrity verification', async () => {
    expect(await auditService.verifyIntegrity()).toEqual(integrity);
  });

  it('preserves detected integrity problems', async () => {
    const altered: AuditIntegrityResponse = {
      ...integrity,
      status: 'ALTERED',
      problems: [
        { id: 12, problem: 'CONTENT_MODIFIED' },
        { id: 13, problem: 'CHAIN_BROKEN' },
      ],
    };

    server.use(http.get('*/api/v1/audit/verify', () => HttpResponse.json(altered)));

    expect(await auditService.verifyIntegrity()).toEqual(altered);
  });

  it('propagates rate limiting errors', async () => {
    server.use(
      http.get('*/api/v1/audit/verify', () =>
        HttpResponse.json({ message: 'Too many requests' }, { status: 429 }),
      ),
    );

    await expect(auditService.verifyIntegrity()).rejects.toMatchObject({
      response: { status: 429 },
    });
  });
});

describe('New audit API contracts', () => {
  it.each(['Admin', 'admin@intelliops.local'])('sends search and role: %s', async (search) => {
    let query: Record<string, string> = {};
    server.use(
      http.get('*/api/v1/audit/logs', ({ request }) => {
        query = Object.fromEntries(new URL(request.url).searchParams);
        return HttpResponse.json({
          data: [record],
          meta: { per_page: 50, next_cursor: null, prev_cursor: null },
        });
      }),
    );
    const result = await auditService.list({ search, actor_role: 'ADMIN', per_page: 50 });
    expect(query).toEqual({ search, actor_role: 'ADMIN', per_page: '50' });
    expect(result.data[0].actor).toEqual(record.actor);
  });
  it('uses the dedicated access logs endpoint with filters and cursor', async () => {
    let query: Record<string, string> = {};
    const response = {
      data: [{ ...record, action: 'AUDIT_VIEWED' }],
      meta: { per_page: 10, next_cursor: null, prev_cursor: 'previous' },
    };
    server.use(
      http.get('*/api/v1/audit/access-logs', ({ request }) => {
        query = Object.fromEntries(new URL(request.url).searchParams);
        return HttpResponse.json(response);
      }),
    );
    expect(
      await auditService.listAccessLogs({
        search: 'Admin',
        actor_role: 'ADMIN',
        cursor: 'next',
        per_page: 10,
      }),
    ).toEqual(response);
    expect(query).toEqual({ search: 'Admin', actor_role: 'ADMIN', cursor: 'next', per_page: '10' });
  });
  it('propagates access logs authorization errors', async () => {
    server.use(
      http.get('*/api/v1/audit/access-logs', () => HttpResponse.json({}, { status: 403 })),
    );
    await expect(auditService.listAccessLogs()).rejects.toMatchObject({
      response: { status: 403 },
    });
  });
});
