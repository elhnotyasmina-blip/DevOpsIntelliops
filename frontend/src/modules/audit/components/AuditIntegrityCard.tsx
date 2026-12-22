import { Shield, ShieldCheck, ShieldAlert } from 'lucide-react';

import Button from '../../../components/ui/Button';

import { AUDIT_PROBLEM_LABELS } from '../constants/audit.constants';

import type { AuditIntegrityResponse } from '../types/audit.types';

interface AuditIntegrityCardProps {
  result: AuditIntegrityResponse | null;
  isLoading: boolean;
  error: string | null;
  onVerify: () => void;
}

export default function AuditIntegrityCard({
  result,
  isLoading,
  error,
  onVerify,
}: AuditIntegrityCardProps) {
  const intact = result?.status === 'INTACT';

  const StatusIcon = !result ? Shield : intact ? ShieldCheck : ShieldAlert;

  return (
    <section
      className="audit-card audit-integrity"
      aria-label="Audit chain integrity"
      aria-busy={isLoading}
    >
      <div className="audit-integrity-header">
        <div className="audit-integrity-info">
          <div
            className={`audit-integrity-icon ${
              !result ? '' : intact ? 'audit-status-success' : 'audit-status-danger'
            }`}
          >
            <StatusIcon size={28} aria-hidden="true" />
          </div>

          <div>
            <h2>Audit chain integrity</h2>

            <p aria-live="polite">
              {isLoading
                ? 'Checking audit chain...'
                : error
                  ? 'Verification unavailable'
                  : !result
                    ? 'Not verified'
                    : intact
                      ? 'Integrity verified'
                      : 'Integrity compromised'}
            </p>
          </div>
        </div>

        <Button size="sm" isLoading={isLoading} onClick={onVerify}>
          <ShieldCheck size={16} aria-hidden="true" />
          Verify integrity
        </Button>
      </div>

      {error && (
        <p className="audit-error" role="alert">
          {error}
        </p>
      )}

      {result && !error && !isLoading && (
        <>
          <dl className="audit-integrity-stats">
            <div>
              <dt>Checked records</dt>
              <dd>{result.checked_rows}</dd>
            </div>

            <div>
              <dt>Detected problems</dt>
              <dd>{result.problems.length}</dd>
            </div>

            <div>
              <dt>Last verification</dt>
              <dd>{new Date(result.checked_at).toLocaleString()}</dd>
            </div>
          </dl>

          {result.problems.length > 0 && (
            <ul className="audit-integrity-problems">
              {result.problems.map((problem) => (
                <li key={`${problem.id}-${problem.problem}`}>
                  Record #{problem.id} — {AUDIT_PROBLEM_LABELS[problem.problem] ?? problem.problem}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
