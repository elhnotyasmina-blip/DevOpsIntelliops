import { useState } from 'react';
import type { FormEvent } from 'react';
import { Search, SlidersHorizontal, X } from 'lucide-react';

import Button from '../../../components/ui/Button';
import Input from '../../../components/ui/Input';

import {
  AUDIT_ACTION_GROUPS,
  AUDIT_ACTOR_TYPES,
  AUDIT_ACTOR_ROLES,
  AUDIT_SUBJECT_TYPES,
  formatAuditLabel,
} from '../constants/audit.constants';

import type { AuditFilters as AuditFilterValues, AuditLogView } from '../types/audit.types';

type Period = 'all' | '24h' | '7d' | '30d' | 'custom';

interface AuditFiltersProps {
  onApply: (filters: AuditFilterValues) => void;
  isLoading: boolean;
  view: AuditLogView;
}

const PERIOD_DURATION: Record<string, number> = {
  '24h': 24 * 60 * 60 * 1000,
  '7d': 7 * 24 * 60 * 60 * 1000,
  '30d': 30 * 24 * 60 * 60 * 1000,
};

function buildFilters(values: AuditFilterValues, period: Period): AuditFilterValues {
  const cleaned: AuditFilterValues = {};

  for (const key of Object.keys(values) as Array<keyof AuditFilterValues>) {
    const value = values[key]?.trim();

    if (value) {
      cleaned[key] = value;
    }
  }

  delete cleaned.from;
  delete cleaned.to;

  if (period === 'custom') {
    const from = values.from ? new Date(values.from) : null;
    const to = values.to ? new Date(values.to) : null;

    if ((from && Number.isNaN(from.getTime())) || (to && Number.isNaN(to.getTime()))) {
      throw new Error('Please enter valid dates.');
    }

    if (from && to && from.getTime() > to.getTime()) {
      throw new Error('The end date must be after the start date.');
    }

    if (from) cleaned.from = from.toISOString();
    if (to) cleaned.to = to.toISOString();
  } else if (period !== 'all') {
    cleaned.from = new Date(Date.now() - PERIOD_DURATION[period]).toISOString();
  }

  return cleaned;
}

export default function AuditFilters({ onApply, isLoading, view }: AuditFiltersProps) {
  const [searchDraft, setSearchDraft] = useState('');
  const [filters, setFilters] = useState<AuditFilterValues>({});
  const [draft, setDraft] = useState<AuditFilterValues>({});
  const [period, setPeriod] = useState<Period>('all');
  const [advanced, setAdvanced] = useState(false);
  const [error, setError] = useState('');

  const advancedCount =
    [filters.actor_id, filters.subject_type, filters.subject_id, filters.trace_id].filter(Boolean)
      .length + Number(period === 'custom');

  const hasAppliedFilters =
    period !== 'all' || Object.values(filters).some((value) => Boolean(value?.trim()));
  const canClear = hasAppliedFilters || searchDraft.length > 0;

  function apply(values: AuditFilterValues, selectedPeriod: Period) {
    try {
      const cleaned = buildFilters(values, selectedPeriod);

      setFilters(values);
      setPeriod(selectedPeriod);
      setError('');

      onApply(cleaned);
      return true;
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Invalid filters.');

      return false;
    }
  }

  function updateQuickFilter(key: 'action' | 'actor_type' | 'actor_role', value: string) {
    apply({ ...filters, [key]: value }, period);
  }

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const search = searchDraft.trim();
    if (search !== (filters.search ?? '')) {
      apply({ ...filters, search }, period);
    }
  }

  function openAdvanced() {
    setDraft({ ...filters });
    setError('');
    setAdvanced(true);
  }

  function closeAdvanced() {
    setAdvanced(false);
    setError('');
  }

  function updateDraft(key: keyof AuditFilterValues, value: string) {
    setDraft((previous) => ({
      ...previous,
      [key]: value,
    }));

    setError('');
  }

  function changePeriod(value: Period) {
    if (value === 'custom') {
      openAdvanced();
      return;
    }

    apply(
      {
        ...filters,
        from: undefined,
        to: undefined,
      },
      value,
    );
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const nextPeriod = draft.from || draft.to ? 'custom' : period === 'custom' ? 'all' : period;

    if (
      apply(
        {
          ...draft,
          action: filters.action,
          actor_type: filters.actor_type,
          actor_role: filters.actor_role,
          search: filters.search,
        },
        nextPeriod,
      )
    ) {
      closeAdvanced();
    }
  }

  function handleReset() {
    setSearchDraft('');
    setFilters({});
    setDraft({});
    setPeriod('all');
    setAdvanced(false);
    setError('');
    if (hasAppliedFilters) onApply({});
  }

  return (
    <div
      className="audit-filters"
      role="group"
      aria-label="Audit log filters"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && advanced) {
          closeAdvanced();
          document.getElementById('audit-advanced-toggle')?.focus();
        }
      }}
    >
      <form
        className="audit-search-form"
        role="search"
        aria-label="Search audit records"
        onSubmit={handleSearch}
      >
        <div className="audit-field audit-search-field">
          <Search size={18} aria-hidden="true" />
          <input
            type="search"
            aria-label="Search by actor name or email"
            placeholder="Search by name or email..."
            maxLength={255}
            value={searchDraft}
            disabled={isLoading}
            onChange={(event) => setSearchDraft(event.target.value)}
          />
        </div>
        <Button type="submit" size="sm" disabled={isLoading}>
          Search
        </Button>
      </form>

      <div className="audit-filter-toolbar">
        {view === 'application' && (
          <div className="audit-field">
            <select
              aria-label="Filter by action"
              value={filters.action ?? ''}
              disabled={isLoading}
              onChange={(event) => updateQuickFilter('action', event.target.value)}
            >
              <option value="">All actions</option>

              {AUDIT_ACTION_GROUPS.map((group) => (
                <optgroup key={group.label} label={group.label}>
                  {group.actions.map((action) => (
                    <option key={action} value={action}>
                      {formatAuditLabel(action)}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>
        )}

        <div className="audit-field">
          <select
            aria-label="Filter by actor type"
            value={filters.actor_type ?? ''}
            disabled={isLoading}
            onChange={(event) => updateQuickFilter('actor_type', event.target.value)}
          >
            <option value="">All actors</option>

            {AUDIT_ACTOR_TYPES.map((type) => (
              <option key={type} value={type}>
                {formatAuditLabel(type)}
              </option>
            ))}
          </select>
        </div>

        <div className="audit-field">
          <select
            aria-label="Filter by actor role"
            value={filters.actor_role ?? ''}
            disabled={isLoading}
            onChange={(event) => updateQuickFilter('actor_role', event.target.value)}
          >
            <option value="">All roles</option>
            {AUDIT_ACTOR_ROLES.map((role) => (
              <option key={role} value={role}>
                {role}
              </option>
            ))}
          </select>
        </div>

        <div className="audit-field">
          <select
            aria-label="Filter by period"
            value={period}
            disabled={isLoading}
            onChange={(event) => changePeriod(event.target.value as Period)}
          >
            <option value="all">All time</option>
            <option value="24h">Last 24 hours</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
            <option value="custom">Custom range</option>
          </select>
        </div>

        <Button
          id="audit-advanced-toggle"
          variant="secondary"
          size="sm"
          disabled={isLoading}
          aria-expanded={advanced}
          aria-controls="audit-advanced-filters"
          onClick={advanced ? closeAdvanced : openAdvanced}
        >
          <SlidersHorizontal size={16} aria-hidden="true" />
          Filters
          {advancedCount > 0 && <span className="audit-filter-count">{advancedCount}</span>}
        </Button>

        <Button variant="ghost" size="sm" disabled={isLoading || !canClear} onClick={handleReset}>
          <X size={16} aria-hidden="true" />
          Clear filters
        </Button>
      </div>

      <form
        id="audit-advanced-filters"
        className="audit-advanced-panel"
        aria-label="Advanced audit filters"
        hidden={!advanced}
        onSubmit={handleSubmit}
      >
        <div className="audit-advanced-header">
          <h3>Advanced filters</h3>

          <Button
            variant="ghost"
            size="sm"
            aria-label="Close advanced filters"
            onClick={closeAdvanced}
          >
            <X size={18} aria-hidden="true" />
          </Button>
        </div>

        <div className="audit-filter-grid">
          <Input
            id="audit-actor-id"
            label="Actor ID"
            placeholder="Enter actor ID"
            maxLength={100}
            value={draft.actor_id ?? ''}
            onChange={(event) => updateDraft('actor_id', event.target.value)}
          />

          <div className="audit-field">
            <label htmlFor="audit-subject-type">Subject type</label>

            <select
              id="audit-subject-type"
              value={draft.subject_type ?? ''}
              onChange={(event) => updateDraft('subject_type', event.target.value)}
            >
              <option value="">All subjects</option>

              {AUDIT_SUBJECT_TYPES.map((type) => (
                <option key={type} value={type}>
                  {formatAuditLabel(type)}
                </option>
              ))}
            </select>
          </div>

          <Input
            id="audit-subject-id"
            label="Subject ID"
            placeholder="Enter subject ID"
            maxLength={50}
            value={draft.subject_id ?? ''}
            onChange={(event) => updateDraft('subject_id', event.target.value)}
          />

          <Input
            id="audit-trace-id"
            label="Trace ID"
            placeholder="Enter trace ID"
            maxLength={100}
            value={draft.trace_id ?? ''}
            onChange={(event) => updateDraft('trace_id', event.target.value)}
          />

          <div className="audit-field">
            <label htmlFor="audit-from">From</label>

            <input
              id="audit-from"
              type="datetime-local"
              value={draft.from ?? ''}
              onChange={(event) => updateDraft('from', event.target.value)}
            />
          </div>

          <div className="audit-field">
            <label htmlFor="audit-to">To</label>

            <input
              id="audit-to"
              type="datetime-local"
              value={draft.to ?? ''}
              onChange={(event) => updateDraft('to', event.target.value)}
            />
          </div>
        </div>

        <p className="audit-muted">Custom dates use your local timezone.</p>

        {error && (
          <p className="audit-error" role="alert">
            {error}
          </p>
        )}

        <div className="audit-filter-actions">
          <Button variant="secondary" size="sm" onClick={closeAdvanced}>
            Cancel
          </Button>

          <Button type="submit" size="sm" isLoading={isLoading}>
            <Search size={16} aria-hidden="true" />
            Apply filters
          </Button>
        </div>
      </form>
    </div>
  );
}
