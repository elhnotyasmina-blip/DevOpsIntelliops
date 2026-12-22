import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { RefreshCw } from 'lucide-react';

import Button from '../../../components/ui/Button';

import AuditFilters from '../components/AuditFilters';
import AuditTable from '../components/AuditTable';
import AuditDetailsModal from '../components/AuditDetailsModal';
import AuditIntegrityCard from '../components/AuditIntegrityCard';

import { auditService } from '../services/auditService';

import { DEFAULT_AUDIT_PAGE_SIZE } from '../constants/audit.constants';

import type {
  AuditFilters as AuditFilterValues,
  AuditListParams,
  AuditLogView,
  AuditListResponse,
  AuditLog,
  AuditIntegrityResponse,
} from '../types/audit.types';

import './AuditLogsPage.css';

function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    switch (error.response?.status) {
      case 403:
        return 'You are not authorized to access the audit log.';
      case 404:
        return 'Audit record not found.';
      case 422:
        return 'Invalid audit filters. Please check your input.';
      case 429:
        return 'Too many requests. Please try again later.';
      default:
        return 'Unable to complete the request. Please try again.';
    }
  }

  return 'An unexpected error occurred.';
}

export default function AuditLogsPage() {
  const [view, setView] = useState<AuditLogView>('application');
  const [query, setQuery] = useState<AuditListParams>({
    per_page: DEFAULT_AUDIT_PAGE_SIZE,
  });

  const [refreshKey, setRefreshKey] = useState(0);

  const [list, setList] = useState<AuditListResponse | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<number | null>(null);

  const [detail, setDetail] = useState<AuditLog | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [integrity, setIntegrity] = useState<AuditIntegrityResponse | null>(null);

  const [verifying, setVerifying] = useState(false);

  const [integrityError, setIntegrityError] = useState<string | null>(null);

  const detailRequest = useRef<AbortController | null>(null);
  const integrityRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function loadLogs() {
      setIsLoading(true);
      setListError(null);
      setList(null);

      try {
        const response =
          view === 'application'
            ? await auditService.list(query, controller.signal)
            : await auditService.listAccessLogs(query, controller.signal);

        if (!controller.signal.aborted) {
          setList(response);
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setListError(getErrorMessage(error));
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    const timer = window.setTimeout(() => {
      void loadLogs();
    }, 0);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, refreshKey, view]);

  useEffect(() => {
    return () => {
      detailRequest.current?.abort();
      integrityRequest.current?.abort();
    };
  }, []);

  function changeView(nextView: AuditLogView) {
    if (nextView === view) return;
    closeDetails();
    setList(null);
    setListError(null);
    setIsLoading(true);
    setQuery((previous) => ({ per_page: previous.per_page }));
    setView(nextView);
  }

  function applyFilters(filters: AuditFilterValues) {
    setQuery((previous) => ({
      ...filters,
      per_page: previous.per_page,
    }));
  }

  function changePage(cursor: string) {
    setQuery((previous) => ({
      ...previous,
      cursor,
    }));
  }

  function changePageSize(size: number) {
    setQuery((previous) => ({
      ...previous,
      per_page: size,
      cursor: undefined,
    }));
  }

  function refresh() {
    setQuery((previous) => ({
      ...previous,
      cursor: undefined,
    }));
  }

  async function viewDetails(id: number) {
    detailRequest.current?.abort();

    const controller = new AbortController();
    detailRequest.current = controller;

    setSelectedId(id);
    setDetail(null);
    setDetailError(null);
    setDetailLoading(true);

    try {
      const response = await auditService.getById(id, controller.signal);

      if (!controller.signal.aborted) {
        setDetail(response);
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setDetailError(getErrorMessage(error));
      }
    } finally {
      if (!controller.signal.aborted) {
        setDetailLoading(false);
      }
    }
  }

  function closeDetails() {
    detailRequest.current?.abort();
    setSelectedId(null);
    setDetail(null);
    setDetailError(null);
    setDetailLoading(false);
  }

  async function verifyIntegrity() {
    integrityRequest.current?.abort();

    const controller = new AbortController();
    integrityRequest.current = controller;

    setVerifying(true);
    setIntegrityError(null);
    setIntegrity(null);

    try {
      const response = await auditService.verifyIntegrity(controller.signal);

      if (!controller.signal.aborted) {
        setIntegrity(response);
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setIntegrityError(getErrorMessage(error));
      }
    } finally {
      if (!controller.signal.aborted) {
        setVerifying(false);
      }
    }
  }

  return (
    <main className="audit-page">
      <header className="audit-page-header">
        <div>
          <div className="audit-page-title">
            <h1>Audit Log</h1>
          </div>

          <p>Monitor platform activity, security events and audit trail integrity.</p>
        </div>

        <Button variant="secondary" size="sm" disabled={isLoading} onClick={refresh}>
          <RefreshCw size={16} aria-hidden="true" />
          Refresh
        </Button>
      </header>

      <AuditIntegrityCard
        result={integrity}
        isLoading={verifying}
        error={integrityError}
        onVerify={() => void verifyIntegrity()}
      />

      <div className="audit-view-tabs" role="group" aria-label="Audit log view">
        <button
          type="button"
          className={`audit-view-tab ${view === 'application' ? 'audit-view-tab--active' : ''}`}
          aria-pressed={view === 'application'}
          onClick={() => changeView('application')}
        >
          Application logs
        </button>
        <button
          type="button"
          className={`audit-view-tab ${view === 'access' ? 'audit-view-tab--active' : ''}`}
          aria-pressed={view === 'access'}
          onClick={() => changeView('access')}
        >
          Access logs
        </button>
      </div>

      <AuditTable
        filters={
          <AuditFilters key={view} view={view} onApply={applyFilters} isLoading={isLoading} />
        }
        logs={list?.data ?? []}
        pagination={list?.meta ?? null}
        pageSize={query.per_page ?? DEFAULT_AUDIT_PAGE_SIZE}
        isLoading={isLoading}
        error={listError}
        onViewDetails={(id) => void viewDetails(id)}
        onPageChange={changePage}
        onPageSizeChange={changePageSize}
        onRetry={() => setRefreshKey((previous) => previous + 1)}
      />

      {selectedId !== null && (
        <AuditDetailsModal
          id={selectedId}
          log={detail}
          isLoading={detailLoading}
          error={detailError}
          onClose={closeDetails}
        />
      )}
    </main>
  );
}
