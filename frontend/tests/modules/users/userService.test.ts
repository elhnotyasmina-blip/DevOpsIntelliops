import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';

import { userService } from '../../../src/modules/users/services/userService';
import type { UserMutationResponse } from '../../../src/modules/users/types/user.types';
import { makeUser } from '../../fixtures/users';

/**
 * Objectif : le frontend parle EXACTEMENT comme le backend l'attend (routes de
 * backend/app/Modules/Users/Routes/api.php). On utilise le vrai axios et le vrai
 * service ; seul le réseau est simulé (msw). Une route ou un paramètre inconnu fait échouer le test.
 */
interface RecordedRequest {
  method: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
}

let requests: RecordedRequest[] = [];

async function record(request: Request): Promise<void> {
  const url = new URL(request.url);
  const text = await request.text();

  requests.push({
    method: request.method,
    path: url.pathname,
    query: url.searchParams,
    body: text ? JSON.parse(text) : undefined,
  });
}

const server = setupServer(
  http.get('*/sanctum/csrf-cookie', async ({ request }) => {
    await record(request);
    return new HttpResponse(null, { status: 204 });
  }),
  http.get('*/api/v1/users', async ({ request }) => {
    await record(request);
    return HttpResponse.json({
      data: [makeUser()],
      meta: { current_page: 2, per_page: 25, total: 31, last_page: 2 },
      counts: { total: 31, active: 20, pending: 6, inactive: 5 },
    });
  }),
  http.get('*/api/v1/users/:id/activity', async ({ request }) => {
    await record(request);
    return HttpResponse.json({
      data: {
        statistics: {
          approved_actions: 12,
          rejected_actions: 3,
          total_decisions: 15,
          incidents_updated: null,
        },
      },
    });
  }),
  http.get('*/api/v1/users/:id', async ({ request, params }) => {
    await record(request);
    return HttpResponse.json({ data: makeUser({ id: Number(params.id) }) });
  }),
  http.post('*/api/v1/users', async ({ request }) => {
    await record(request);
    return HttpResponse.json(
      { message: 'User invited successfully.', data: makeUser({ id: 50 }), invitation_sent: true },
      { status: 201 },
    );
  }),
  http.patch('*/api/v1/users/:id', async ({ request, params }) => {
    await record(request);
    return HttpResponse.json({
      message: 'User updated successfully.',
      data: makeUser({ id: Number(params.id) }),
    });
  }),
  http.post('*/api/v1/users/:id/:action', async ({ request, params }) => {
    await record(request);
    return HttpResponse.json({
      message: `${String(params.action)} done`,
      data: makeUser({ id: Number(params.id) }),
    });
  }),
);

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => {
  requests = [];
});

describe('userService.list', () => {
  it('translates the page filters into the query the backend validates', async () => {
    const result = await userService.list({
      search: 'sar',
      role: '',
      status: 'ACTIVE',
      sort: 'name',
      page: 2,
      per_page: 25,
    });

    const [request] = requests;
    expect(request.path).toBe('/api/v1/users');
    expect(Object.fromEntries(request.query)).toEqual({
      search: 'sar',
      status: 'ACTIVE',
      sort_by: 'name',
      sort_direction: 'asc',
      page: '2',
      per_page: '25',
    });
    // le backend dit "counts", la page lit "stats"
    expect(result.stats).toEqual({ total: 31, active: 20, pending: 6, inactive: 5 });
    expect(result.meta.last_page).toBe(2);
    expect(result.data).toHaveLength(1);
  });

  it.each([
    ['recent', { sort_by: 'created_at', sort_direction: 'desc' }],
    ['login', { sort_by: 'last_login_at', sort_direction: 'desc' }],
  ] as const)(
    'maps the "%s" sort of the menu to sort_by / sort_direction',
    async (sort, expected) => {
      await userService.list({ sort });

      expect(Object.fromEntries(requests[0].query)).toEqual(expected);
    },
  );
});

describe('userService.get', () => {
  it('reads the full sheet of one user', async () => {
    const user = await userService.get(9);

    expect(requests[0]).toMatchObject({ method: 'GET', path: '/api/v1/users/9' });
    expect(user.id).toBe(9);
  });
});

describe('userService mutations', () => {
  it('invites a user with name, email and role', async () => {
    const result = await userService.create({
      name: 'Lina',
      email: 'lina@intelliops.local',
      role: 'AI',
    });

    expect(requests.map((r) => r.path)).toEqual(['/sanctum/csrf-cookie', '/api/v1/users']);
    expect(requests[1]).toMatchObject({
      method: 'POST',
      body: { name: 'Lina', email: 'lina@intelliops.local', role: 'AI' },
    });
    expect(result.message).toBe('User invited successfully.');
    expect(result.user.id).toBe(50);
  });

  it('updates with PATCH and leaves the role out when it is not provided (the backend refuses null)', async () => {
    await userService.update(7, { name: 'New name', email: 'new@intelliops.local' });

    expect(requests[1].method).toBe('PATCH');
    expect(requests[1].path).toBe('/api/v1/users/7');
    expect(requests[1].body).toEqual({ name: 'New name', email: 'new@intelliops.local' });
  });

  it('sends the role when it is provided', async () => {
    await userService.update(7, { name: 'N', email: 'n@intelliops.local', role: 'DEVOPS' });

    expect(requests[1].body).toMatchObject({ role: 'DEVOPS' });
  });

  it.each([
    ['deactivate', '/api/v1/users/7/deactivate', () => userService.deactivate(7)],
    ['reactivate', '/api/v1/users/7/reactivate', () => userService.reactivate(7)],
    [
      'cancelInvitation',
      '/api/v1/users/7/cancel-invitation',
      () => userService.cancelInvitation(7),
    ],
    [
      'resendInvitation',
      '/api/v1/users/7/resend-invitation',
      () => userService.resendInvitation(7),
    ],
  ] as [string, string, () => Promise<UserMutationResponse>][])(
    '%s calls POST %s, after fetching the CSRF cookie, and returns the user',
    async (_name, path, call) => {
      const result = await call();

      // Sanctum : sans cookie CSRF préalable, le backend répondrait 419
      expect(requests.map((r) => r.path)).toEqual(['/sanctum/csrf-cookie', path]);
      expect(requests[1].method).toBe('POST');
      // le backend répond { message, data } ; les composants reçoivent { message, user }
      expect(result.user.id).toBe(7);
      expect(result).not.toHaveProperty('data');
    },
  );

  it('asks the backend to send a password reset link', async () => {
    const result = await userService.sendPasswordReset(7);

    expect(requests[1]).toMatchObject({
      method: 'POST',
      path: '/api/v1/users/7/send-password-reset',
    });
    expect(result.message).toBe('send-password-reset done');
  });

  it('does not hide backend validation errors, so the form can show them', async () => {
    server.use(
      http.post('*/api/v1/users', () =>
        HttpResponse.json(
          { message: 'Invalid.', errors: { email: ['Email already in use.'] } },
          { status: 422 },
        ),
      ),
    );

    await expect(
      userService.create({ name: 'X', email: 'x@intelliops.local', role: 'AI' }),
    ).rejects.toMatchObject({
      response: { status: 422, data: { errors: { email: ['Email already in use.'] } } },
    });
  });
});

describe('userService.activity', () => {
  it('asks for the chosen period and reads the backend statistics', async () => {
    const activity = await userService.activity(7, '90d');

    expect(requests[0].path).toBe('/api/v1/users/7/activity');
    expect(requests[0].query.get('period')).toBe('90d');
    expect(activity.stats).toEqual({ approved: 12, rejected: 3, incidents_updated: null });
  });
});
