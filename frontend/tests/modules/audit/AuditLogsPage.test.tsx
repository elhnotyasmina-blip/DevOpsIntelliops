import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import AuditLogsPage from '../../../src/modules/audit/pages/AuditLogsPage';
import { auditService } from '../../../src/modules/audit/services/auditService';

import type {
  AuditLog,
  AuditListResponse,
  AuditIntegrityResponse,
} from '../../../src/modules/audit/types/audit.types';

vi.mock('../../../src/modules/audit/services/auditService', () => ({
  auditService: {
    list: vi.fn(),
    listAccessLogs: vi.fn(),
    getById: vi.fn(),
    verifyIntegrity: vi.fn(),
  },
}));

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

const listResponse: AuditListResponse = {
  data: [record],
  meta: {
    per_page: 50,
    next_cursor: 'next-cursor',
    prev_cursor: null,
  },
};

const integrityResponse: AuditIntegrityResponse = {
  status: 'INTACT',
  checked_rows: 60,
  checked_at: '2026-12-13T19:38:43Z',
  problems: [],
};

const listMock = vi.mocked(auditService.list);
const accessMock = vi.mocked(auditService.listAccessLogs);
const detailMock = vi.mocked(auditService.getById);
const verifyMock = vi.mocked(auditService.verifyIntegrity);

async function renderPage() {
  const user = userEvent.setup();

  render(<AuditLogsPage />);

  await screen.findByText('Successful authentication');

  return user;
}

beforeEach(() => {
  vi.resetAllMocks();

  HTMLDialogElement.prototype.showModal = vi.fn(function (this: HTMLDialogElement) {
    this.setAttribute('open', '');
  });

  HTMLDialogElement.prototype.close = vi.fn(function (this: HTMLDialogElement) {
    this.removeAttribute('open');
  });

  listMock.mockResolvedValue(listResponse);
  accessMock.mockResolvedValue({ ...listResponse, data: [{ ...record, action: 'AUDIT_VIEWED' }] });
  detailMock.mockResolvedValue(record);
  verifyMock.mockResolvedValue(integrityResponse);
});

describe('AuditLogsPage — activity history', () => {
  it('loads and displays audit records', async () => {
    await renderPage();

    expect(screen.getByRole('heading', { name: 'Audit Log' })).toBeInTheDocument();

    expect(within(screen.getByRole('table')).getByText('User login succeeded')).toBeInTheDocument();
    expect(screen.getByText('Admin')).toBeInTheDocument();
    expect(screen.getByText('Successful authentication')).toBeInTheDocument();

    expect(listMock).toHaveBeenCalledWith({ per_page: 50 }, expect.any(AbortSignal));
  });

  it('displays a loading state while retrieving records', () => {
    listMock.mockReturnValue(new Promise(() => {}));

    render(<AuditLogsPage />);

    expect(screen.getByText('Loading audit records...')).toBeInTheDocument();
  });

  it('displays an empty history when no records match', async () => {
    listMock.mockResolvedValue({
      data: [],
      meta: {
        per_page: 50,
        next_cursor: null,
        prev_cursor: null,
      },
    });

    render(<AuditLogsPage />);

    expect(await screen.findByText('No audit records found')).toBeInTheDocument();
  });

  it('displays an error and allows retrying the request', async () => {
    listMock.mockRejectedValueOnce(new Error('Network failure'));

    const user = userEvent.setup();

    render(<AuditLogsPage />);

    expect(await screen.findByRole('alert')).toHaveTextContent('An unexpected error occurred.');

    await user.click(screen.getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText('Successful authentication')).toBeInTheDocument();

    expect(listMock).toHaveBeenCalledTimes(2);
  });

  it('refreshes the audit history', async () => {
    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'Refresh' }));

    await waitFor(() => {
      expect(listMock).toHaveBeenCalledTimes(2);
    });
  });
});

describe('AuditLogsPage — filters', () => {
  it('filters records by action', async () => {
    const user = await renderPage();

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Filter by action' }),
      'USER_LOGIN_SUCCEEDED',
    );

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith(
        {
          action: 'USER_LOGIN_SUCCEEDED',
          per_page: 50,
        },
        expect.any(AbortSignal),
      );
    });
  });

  it('filters records by actor type', async () => {
    const user = await renderPage();

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Filter by actor type' }),
      'AGENT',
    );

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith(
        {
          actor_type: 'AGENT',
          per_page: 50,
        },
        expect.any(AbortSignal),
      );
    });
  });

  it('converts a relative period into an ISO date filter', async () => {
    const user = await renderPage();

    const before = Date.now() - 24 * 60 * 60 * 1000;

    await user.selectOptions(screen.getByRole('combobox', { name: 'Filter by period' }), '24h');

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith(
        {
          from: expect.any(String),
          per_page: 50,
        },
        expect.any(AbortSignal),
      );
    });

    const lastCall = listMock.mock.calls.at(-1);
    const from = lastCall?.[0]?.from;

    expect(from).toBeDefined();

    const timestamp = Date.parse(from!);

    expect(timestamp).toBeGreaterThanOrEqual(before);
    expect(timestamp).toBeLessThanOrEqual(Date.now() - 24 * 60 * 60 * 1000);
  });

  it('applies advanced filters', async () => {
    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'Filters', exact: true }));

    await user.type(screen.getByLabelText('Actor ID'), '2');

    await user.selectOptions(screen.getByLabelText('Subject type'), 'SOURCE');

    await user.type(screen.getByLabelText('Subject ID'), '4');
    await user.type(screen.getByLabelText('Trace ID'), 'trace-42');

    await user.click(screen.getByRole('button', { name: 'Apply filters' }));

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith(
        {
          actor_id: '2',
          subject_type: 'SOURCE',
          subject_id: '4',
          trace_id: 'trace-42',
          per_page: 50,
        },
        expect.any(AbortSignal),
      );
    });
  });

  it('rejects an invalid custom date range without calling the API', async () => {
    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'Filters', exact: true }));

    fireEvent.change(screen.getByLabelText('From'), {
      target: { value: '2026-12-13T12:00' },
    });

    fireEvent.change(screen.getByLabelText('To'), {
      target: { value: '2026-12-12T12:00' },
    });

    await user.click(screen.getByRole('button', { name: 'Apply filters' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The end date must be after the start date.',
    );

    expect(listMock).toHaveBeenCalledTimes(1);
  });

  it('resets all active filters', async () => {
    const user = await renderPage();

    const actionFilter = screen.getByRole('combobox', {
      name: 'Filter by action',
    });

    await user.selectOptions(actionFilter, 'USER_LOGIN_SUCCEEDED');

    await waitFor(() => {
      expect(listMock).toHaveBeenCalledTimes(2);
      expect(actionFilter).toBeEnabled();
    });

    await user.click(screen.getByRole('button', { name: 'Clear filters' }));

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith({ per_page: 50 }, expect.any(AbortSignal));
    });

    expect(actionFilter).toHaveValue('');
  });
});

describe('AuditLogsPage — cursor pagination', () => {
  it('disables previous navigation on the first page', async () => {
    await renderPage();

    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled();

    expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled();
  });

  it('navigates to the next page using the backend cursor', async () => {
    const user = await renderPage();

    listMock.mockResolvedValue({
      data: [record],
      meta: {
        per_page: 50,
        next_cursor: null,
        prev_cursor: 'previous-cursor',
      },
    });

    await user.click(screen.getByRole('button', { name: 'Next' }));

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith(
        {
          per_page: 50,
          cursor: 'next-cursor',
        },
        expect.any(AbortSignal),
      );

      expect(screen.getByRole('button', { name: 'Previous' })).toBeEnabled();

      expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
    });

    await user.click(screen.getByRole('button', { name: 'Previous' }));

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith(
        {
          per_page: 50,
          cursor: 'previous-cursor',
        },
        expect.any(AbortSignal),
      );
    });
  });

  it('resets the cursor when applying a new filter', async () => {
    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'Next' }));

    const actionFilter = screen.getByRole('combobox', {
      name: 'Filter by action',
    });

    await waitFor(() => {
      expect(listMock).toHaveBeenCalledTimes(2);
      expect(actionFilter).toBeEnabled();
    });

    await user.selectOptions(actionFilter, 'USER_LOGIN_SUCCEEDED');

    await waitFor(() => {
      expect(listMock).toHaveBeenLastCalledWith(
        {
          action: 'USER_LOGIN_SUCCEEDED',
          per_page: 50,
        },
        expect.any(AbortSignal),
      );
    });
  });
});

describe('AuditLogsPage — record details', () => {
  it('retrieves the selected record and displays its details', async () => {
    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'View audit record 30' }));

    await waitFor(() => {
      expect(detailMock).toHaveBeenCalledWith(30, expect.any(AbortSignal));
    });

    expect(await screen.findByText('Activity summary')).toBeInTheDocument();

    expect(screen.getByText('Performed by')).toBeInTheDocument();
    expect(screen.getByText('Technical details')).toBeInTheDocument();
  });
});

describe('AuditLogsPage — chain integrity', () => {
  it('does not verify the chain automatically', async () => {
    await renderPage();

    expect(screen.getByText('Not verified')).toBeInTheDocument();
    expect(verifyMock).not.toHaveBeenCalled();
  });

  it('displays a successful integrity verification', async () => {
    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'Verify integrity' }));

    expect(await screen.findByText('Integrity verified')).toBeInTheDocument();

    const section = screen.getByRole('region', {
      name: 'Audit chain integrity',
    });

    expect(within(section).getByText('60')).toBeInTheDocument();
    expect(within(section).getByText('0')).toBeInTheDocument();

    expect(verifyMock).toHaveBeenCalledWith(expect.any(AbortSignal));
  });

  it('displays detected integrity problems', async () => {
    verifyMock.mockResolvedValue({
      ...integrityResponse,
      status: 'ALTERED',
      problems: [
        { id: 12, problem: 'CONTENT_MODIFIED' },
        { id: 13, problem: 'CHAIN_BROKEN' },
      ],
    });

    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'Verify integrity' }));

    expect(await screen.findByText('Integrity compromised')).toBeInTheDocument();

    expect(screen.getByText('Record #12 — Record content has been modified')).toBeInTheDocument();

    expect(screen.getByText('Record #13 — Audit chain has been broken')).toBeInTheDocument();
  });

  it('displays an integrity verification error', async () => {
    verifyMock.mockRejectedValueOnce({
      isAxiosError: true,
      response: { status: 429 },
    });

    const user = await renderPage();

    await user.click(screen.getByRole('button', { name: 'Verify integrity' }));

    expect(await screen.findByText('Verification unavailable')).toBeInTheDocument();

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Too many requests. Please try again later.',
    );
  });
});

describe('AuditLogsPage — new filters and views', () => {
  it.each(['Admin', 'admin@intelliops.local'])('submits search explicitly: %s', async (search) => {
    const user = await renderPage();
    await user.type(screen.getByRole('searchbox'), search);
    expect(listMock).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole('button', { name: 'Search', exact: true }));
    await waitFor(() =>
      expect(listMock).toHaveBeenLastCalledWith({ search, per_page: 50 }, expect.any(AbortSignal)),
    );
  });
  it('submits a trimmed search with Enter', async () => {
    const user = await renderPage();
    await user.type(screen.getByRole('searchbox'), '  Admin  {Enter}');
    await waitFor(() =>
      expect(listMock).toHaveBeenLastCalledWith(
        { search: 'Admin', per_page: 50 },
        expect.any(AbortSignal),
      ),
    );
  });
  it('filters by actor role', async () => {
    const user = await renderPage();
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Filter by actor role' }),
      'ADMIN',
    );
    await waitFor(() =>
      expect(listMock).toHaveBeenLastCalledWith(
        { actor_role: 'ADMIN', per_page: 50 },
        expect.any(AbortSignal),
      ),
    );
  });
  it('combines search and role', async () => {
    const user = await renderPage();
    await user.type(screen.getByRole('searchbox'), 'Admin{Enter}');
    const role = screen.getByRole('combobox', { name: 'Filter by actor role' });
    await waitFor(() => {
      expect(listMock).toHaveBeenCalledTimes(2);
      expect(role).toBeEnabled();
    });
    await user.selectOptions(role, 'ADMIN');
    await waitFor(() =>
      expect(listMock).toHaveBeenLastCalledWith(
        { search: 'Admin', actor_role: 'ADMIN', per_page: 50 },
        expect.any(AbortSignal),
      ),
    );
  });
  it('switches to access logs and hides the action filter', async () => {
    const user = await renderPage();
    await user.click(screen.getByRole('button', { name: 'Access logs' }));
    expect(await screen.findByText('Audit history consulted')).toBeInTheDocument();
    expect(accessMock).toHaveBeenCalledWith({ per_page: 50 }, expect.any(AbortSignal));
    expect(screen.queryByRole('combobox', { name: 'Filter by action' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Application logs' }));
    expect(await screen.findByText('Successful authentication')).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Filter by action' })).toBeInTheDocument();
  });
  it('resets the cursor when switching views', async () => {
    const user = await renderPage();
    await user.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() =>
      expect(listMock).toHaveBeenLastCalledWith(
        { per_page: 50, cursor: 'next-cursor' },
        expect.any(AbortSignal),
      ),
    );
    await user.click(screen.getByRole('button', { name: 'Access logs' }));
    await waitFor(() =>
      expect(accessMock).toHaveBeenLastCalledWith({ per_page: 50 }, expect.any(AbortSignal)),
    );
  });
  it('disables Clear filters initially', async () => {
    await renderPage();
    expect(screen.getByRole('button', { name: 'Clear filters' })).toBeDisabled();
  });
  it('clears an unsubmitted search without a new request', async () => {
    const user = await renderPage();
    const search = screen.getByRole('searchbox');
    await user.type(search, 'Admin');
    await user.click(screen.getByRole('button', { name: 'Clear filters' }));
    expect(search).toHaveValue('');
    expect(listMock).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button', { name: 'Clear filters' })).toBeDisabled();
  });
  it('displays email and current role in the table and modal', async () => {
    const user = await renderPage();
    const table = within(screen.getByRole('table'));
    expect(table.getByText('admin@intelliops.local')).toBeInTheDocument();
    expect(table.getByText('ADMIN')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'View audit record 30' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(await dialog.findByText('Current actor role')).toBeInTheDocument();
    expect(dialog.getByText('admin@intelliops.local')).toBeInTheDocument();
    expect(dialog.getByText('ADMIN')).toBeInTheDocument();
  });
});
