import { useEffect, useRef } from 'react';
import { X, FileCheck, Code2, ChevronDown } from 'lucide-react';

import Button from '../../../components/ui/Button';
import { formatAuditLabel } from '../constants/audit.constants';
import { getAuditActorName, getAuditDetailFields, getAuditSummary } from '../utils/audit.utils';
import type { AuditLog } from '../types/audit.types';

interface AuditDetailsModalProps {
  id: number;
  log: AuditLog | null;
  isLoading: boolean;
  error: string | null;
  onClose: () => void;
}

export default function AuditDetailsModal({
  id,
  log,
  isLoading,
  error,
  onClose,
}: AuditDetailsModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }

    return () => {
      dialog?.close();
    };
  }, []);

  const fields = log ? getAuditDetailFields(log) : [];

  return (
    <dialog
      ref={dialogRef}
      className="audit-dialog"
      aria-labelledby="audit-dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className="audit-dialog-header">
        <div className="audit-dialog-heading">
          <div className="audit-dialog-icon">
            <FileCheck size={24} aria-hidden="true" />
          </div>

          <div>
            <h2 id="audit-dialog-title">{log ? formatAuditLabel(log.action) : 'Audit record'}</h2>

            <p className="audit-muted">Audit record #{id}</p>
          </div>
        </div>

        <Button variant="ghost" size="sm" aria-label="Close audit details" onClick={onClose}>
          <X size={20} aria-hidden="true" />
        </Button>
      </div>

      {isLoading && <p role="status">Loading record details...</p>}

      {error && (
        <p className="audit-error" role="alert">
          {error}
        </p>
      )}

      {log && !isLoading && !error && (
        <>
          <section className="audit-dialog-section">
            <h3>Performed by</h3>

            <div className="audit-actor-card">
              <div className="audit-actor-avatar" aria-hidden="true">
                {getAuditActorName(log.actor).charAt(0).toUpperCase()}
              </div>

              <div className="audit-cell-stack">
                <strong>{getAuditActorName(log.actor)}</strong>

                <span className="audit-muted">{formatAuditLabel(log.actor.type)}</span>
              </div>
            </div>

            <p className="audit-muted">
              <time dateTime={log.occurred_at}>{new Date(log.occurred_at).toLocaleString()}</time>
            </p>
          </section>

          <section className="audit-dialog-section">
            <h3>Activity summary</h3>

            <p className="audit-summary-card">{getAuditSummary(log)}</p>
          </section>

          {fields.length > 0 && (
            <section className="audit-dialog-section">
              <h3>Event information</h3>

              <dl className="audit-detail-grid">
                {fields.map((field) => (
                  <div key={field.label}>
                    <dt>{field.label}</dt>
                    <dd className="audit-detail-value">{field.value}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}

          <details className="audit-technical-details">
            <summary>
              <Code2 size={18} aria-hidden="true" />
              <span>Technical details</span>
              <ChevronDown size={18} className="audit-technical-chevron" aria-hidden="true" />
            </summary>

            <dl className="audit-detail-grid">
              <div>
                <dt>Actor ID</dt>
                <dd>{log.actor.id ?? '—'}</dd>
              </div>

              <div>
                <dt>Actor type</dt>
                <dd>{log.actor.type}</dd>
              </div>

              <div>
                <dt>Subject type</dt>
                <dd>{log.subject?.type ?? '—'}</dd>
              </div>

              <div>
                <dt>Subject ID</dt>
                <dd>{log.subject?.id ?? '—'}</dd>
              </div>

              <div>
                <dt>IP address</dt>
                <dd>{log.ip ?? '—'}</dd>
              </div>

              <div>
                <dt>Action code</dt>
                <dd>{log.action}</dd>
              </div>
            </dl>

            <h3>Raw event data</h3>

            <pre className="audit-json">{JSON.stringify(log.details, null, 2)}</pre>
          </details>
        </>
      )}

      <div className="audit-dialog-footer">
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      </div>
    </dialog>
  );
}
