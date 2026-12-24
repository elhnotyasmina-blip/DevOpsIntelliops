import type { ReactNode } from 'react';

import { ChevronLeft, ChevronRight, Eye, FileSearch } from 'lucide-react';

import Button from '../../../components/ui/Button';

import { AUDIT_PAGE_SIZES, formatAuditLabel } from '../constants/audit.constants';

import type { AuditLog, AuditPagination } from '../types/audit.types';
import { getAuditActorName, getAuditSummary } from '../utils/audit.utils';

interface AuditTableProps {
  filters: ReactNode;
  logs: AuditLog[];
  pagination: AuditPagination | null;
  pageSize: number;
  isLoading: boolean;
  error: string | null;
  onViewDetails: (id: number) => void;
  onPageChange: (cursor: string) => void;
  onPageSizeChange: (size: number) => void;
  onRetry: () => void;
}

export default function AuditTable({
  filters,
  logs,
  pagination,
  pageSize,
  isLoading,
  error,
  onViewDetails,
  onPageChange,
  onPageSizeChange,
  onRetry,
}: AuditTableProps) {
  const previousCursor = pagination?.prev_cursor;
  const nextCursor = pagination?.next_cursor;

  return (
    <section
      className="audit-card audit-table-card"
      aria-label="Audit activity history"
      aria-busy={isLoading}
    >
      {filters}

      {isLoading ? (
        <div className="audit-empty-state" role="status">
          Loading audit records...
        </div>
      ) : error ? (
        <div className="audit-empty-state">
          <p className="audit-error" role="alert">
            {error}
          </p>

          <Button variant="secondary" size="sm" onClick={onRetry}>
            Try again
          </Button>
        </div>
      ) : logs.length === 0 ? (
        <div className="audit-empty-state">
          <FileSearch size={36} aria-hidden="true" />
          <h3>No audit records found</h3>
          <p>Try adjusting your filters.</p>
        </div>
      ) : (
        <div className="audit-table-scroll">
          <table className="audit-table">
            <thead>
              <tr>
                <th scope="col">Timestamp</th>
                <th scope="col">Action</th>
                <th scope="col">Actor</th>
                <th scope="col">Summary</th>
                <th scope="col">Details</th>
              </tr>
            </thead>

            <tbody>
              {logs.map((log) => (
                <tr key={log.id}>
                  <td>
                    <time dateTime={log.occurred_at}>
                      {new Date(log.occurred_at).toLocaleString()}
                    </time>
                  </td>

                  <td>
                    <span className="audit-action-label">{formatAuditLabel(log.action)}</span>
                  </td>

                  <td>
                    <div className="audit-cell-stack">
                      <strong>{getAuditActorName(log.actor)}</strong>

                      {log.actor.email && log.actor.email !== getAuditActorName(log.actor) && (
                        <span className="audit-muted">{log.actor.email}</span>
                      )}

                      <span className="audit-muted">{formatAuditLabel(log.actor.type)}</span>

                      {log.actor.role && (
                        <span className="audit-actor-role" title="Current user role">
                          {log.actor.role}
                        </span>
                      )}
                    </div>
                  </td>

                  <td className="audit-summary-cell">{getAuditSummary(log)}</td>

                  <td>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`View audit record ${log.id}`}
                      onClick={() => onViewDetails(log.id)}
                    >
                      <Eye size={18} aria-hidden="true" />
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="audit-pagination">
        <span className="audit-muted" aria-live="polite">
          {isLoading
            ? 'Loading...'
            : error
              ? 'Records unavailable'
              : `${logs.length} records displayed`}
        </span>

        <div className="audit-pagination-actions">
          <div className="audit-field audit-page-size">
            <label htmlFor="audit-page-size">Rows per page</label>

            <select
              id="audit-page-size"
              value={pageSize}
              disabled={isLoading}
              onChange={(event) => onPageSizeChange(Number(event.target.value))}
            >
              {AUDIT_PAGE_SIZES.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </div>

          <Button
            variant="secondary"
            size="sm"
            disabled={isLoading || Boolean(error) || !previousCursor}
            onClick={() => {
              if (previousCursor) {
                onPageChange(previousCursor);
              }
            }}
          >
            <ChevronLeft size={16} aria-hidden="true" />
            Previous
          </Button>

          <Button
            variant="secondary"
            size="sm"
            disabled={isLoading || Boolean(error) || !nextCursor}
            onClick={() => {
              if (nextCursor) {
                onPageChange(nextCursor);
              }
            }}
          >
            Next
            <ChevronRight size={16} aria-hidden="true" />
          </Button>
        </div>
      </div>
    </section>
  );
}
