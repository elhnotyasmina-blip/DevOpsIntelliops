import { useEffect, useState } from 'react';

import Button from '../../../components/ui/Button';
import { userService } from '../services/userService';
import type { ActivityPeriod, ActivityResponse, ManagedUser } from '../types/user.types';
import { formatDate, getErrorMessage, isInvitationExpired } from '../utils/users.utils';
import { ConfirmDialog } from './Modal';
import { Avatar, StatusPill } from './UserBadges';
import UserForm from './UserForm';

type Tab = 'Overview' | 'Activity';
type DialogKind = 'reset' | 'resend' | 'toggle' | 'edit' | null;

interface UserDetailProps {
  user: ManagedUser;
  onBack: () => void;
  onUserChange: (user: ManagedUser) => void;
  onNotice: (message: string) => void;
}

const PERIODS: { value: ActivityPeriod; label: string }[] = [
  { value: 'all', label: 'All time' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
  { value: '90d', label: 'Last 90 days' },
];

function UserDetail({ user, onBack, onUserChange, onNotice }: UserDetailProps) {
  const [tab, setTab] = useState<Tab>('Overview');
  const [dialog, setDialog] = useState<DialogKind>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [period, setPeriod] = useState<ActivityPeriod>('30d');
  const [activityResponse, setActivityResponse] = useState<{
    key: string;
    data?: ActivityResponse;
    error?: string;
  } | null>(null);

  const active = user.status === 'ACTIVE';
  const expired = isInvitationExpired(user.invitation_expires_at);

  // La réponse est rattachée à la requête qui l'a produite : si la clé ne correspond plus, on affiche "Loading…"
  const activityKey = `${user.id}|${period}|${user.status}|${user.role}`;
  const activity = activityResponse?.key === activityKey ? (activityResponse.data ?? null) : null;
  const activityError = activityResponse?.key === activityKey ? (activityResponse.error ?? '') : '';

  // Charge l'activité quand l'onglet est ouvert ou que la période / le user change
  useEffect(() => {
    if (tab !== 'Activity') return;
    let cancelled = false;
    userService
      .activity(user.id, period)
      .then((data) => !cancelled && setActivityResponse({ key: activityKey, data }))
      .catch(
        (err) =>
          !cancelled && setActivityResponse({ key: activityKey, error: getErrorMessage(err) }),
      );
    return () => {
      cancelled = true;
    };
  }, [tab, period, user.id, activityKey]);

  async function run(action: () => Promise<{ message: string; user?: ManagedUser }>) {
    setBusy(true);
    setActionError('');
    try {
      const result = await action();
      if (result.user) onUserChange(result.user);
      onNotice(result.message);
      setDialog(null);
    } catch (err) {
      setActionError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const closeDialog = () => {
    setDialog(null);
    setActionError('');
  };

  const toggleLabel =
    user.status === 'INACTIVE'
      ? 'Reactivate account'
      : user.status === 'PENDING'
        ? 'Cancel invitation'
        : 'Deactivate account';

  const decisions = activity ? activity.stats.approved + activity.stats.rejected : 0;
  const approvedShare = activity && decisions ? (activity.stats.approved / decisions) * 100 : 0;

  return (
    <>
      <Button type="button" variant="secondary" onClick={onBack}>
        ‹ Back to users
      </Button>

      <div className="users-panel users-row users-detail-head">
        <div className="users-person">
          <Avatar name={user.name} />
          <div>
            <h2>{user.name}</h2>
            <div className="users-muted">
              {user.email} · {user.role ?? 'No role'}
            </div>
            <StatusPill status={user.status} />
          </div>
        </div>
        <Button type="button" variant="secondary" onClick={() => setDialog('edit')}>
          Edit user
        </Button>
      </div>

      <div className="users-tabs" role="tablist">
        {(['Overview', 'Activity'] as Tab[]).map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            className={tab === t ? 'is-on' : ''}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'Overview' && (
        <>
          <div className="users-panel">
            <h3>Account information</h3>
            <div className="users-info">
              {[
                ['Full name', user.name],
                ['Email', user.email],
                ['Role', user.role ?? 'No role'],
                ['Status', user.status],
                ['Created at', formatDate(user.created_at)],
                ['Activated at', formatDate(user.activated_at)],
                ['Last successful login', formatDate(user.last_login_at)],
              ].map(([label, value]) => (
                <div key={label}>
                  <span className="users-muted">{label}</span>
                  <b>{value}</b>
                </div>
              ))}
            </div>
          </div>

          <div className="users-panel">
            <h3>Administrative security &amp; access</h3>
            <p className="users-muted">
              No personal settings. Passwords and tokens are never displayed.
            </p>
            {user.status === 'PENDING' && (
              <p>
                Invitation expires: {formatDate(user.invitation_expires_at, true)} ·{' '}
                {expired ? 'Expired' : 'Valid'}
              </p>
            )}
            <div className="users-menu">
              {active && (
                <Button type="button" variant="secondary" onClick={() => setDialog('reset')}>
                  Send password reset link
                </Button>
              )}
              {user.status === 'PENDING' && (
                <Button type="button" variant="primary" onClick={() => setDialog('resend')}>
                  Resend invitation
                </Button>
              )}
              {!user.is_protected && (
                <Button
                  variant={user.status === 'INACTIVE' ? 'primary' : 'secondary'}
                  className={user.status === 'INACTIVE' ? '' : 'users-btn--danger'}
                  onClick={() => setDialog('toggle')}
                >
                  {toggleLabel}
                </Button>
              )}
            </div>
            {user.is_protected && (
              <p className="users-muted">
                Protected administrator: role and access cannot be removed.
              </p>
            )}
          </div>
        </>
      )}

      {tab === 'Activity' && (
        <>
          <div className="users-row">
            <h3>Activity statistics</h3>
            <select
              className="users-input users-input--auto"
              value={period}
              onChange={(e) => setPeriod(e.target.value as ActivityPeriod)}
            >
              {PERIODS.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
          {activityError && <p className="users-error">{activityError}</p>}
          {!activity && !activityError && <p className="users-muted">Loading…</p>}
          {activity && (
            <>
              <div className="users-stats">
                {[
                  ['Approved actions', activity.stats.approved],
                  ['Rejected actions', activity.stats.rejected],
                  ['Total decisions', decisions],
                  ['Incidents updated', activity.stats.incidents_updated ?? '—'],
                ].map(([label, value]) => (
                  <div className="users-stat" key={label}>
                    <span className="users-muted">{label}</span>
                    <strong>{value}</strong>
                  </div>
                ))}
              </div>
              <div className="users-panel">
                <h3>Decision distribution</h3>
                <div className={`users-bar ${decisions ? 'users-bar--rejected' : ''}`}>
                  <span style={{ width: `${approvedShare}%` }} />
                </div>
                <p>
                  {activity.stats.approved} approved · {activity.stats.rejected} rejected
                </p>
              </div>
              <div className="users-panel">
                <h3>Account history</h3>
                <div className="users-timeline">
                  {activity.history.length === 0 && (
                    <p className="users-muted">No activity in this period.</p>
                  )}
                  {activity.history.map((h, i) => (
                    <div key={`${h.date}-${i}`}>
                      {h.text}
                      <div className="users-muted">{formatDate(h.date)}</div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </>
      )}

      <p className="users-muted">User #{user.id}</p>

      {dialog === 'edit' && (
        <UserForm
          mode="edit"
          user={user}
          onClose={() => setDialog(null)}
          onSaved={(updated, message) => {
            onUserChange(updated);
            onNotice(message);
            setDialog(null);
          }}
        />
      )}

      {dialog === 'reset' && (
        <ConfirmDialog
          title="Send password reset"
          confirmLabel="Send email"
          busy={busy}
          error={actionError}
          onCancel={closeDialog}
          onConfirm={() => run(() => userService.sendPasswordReset(user.id))}
        >
          <p>
            Send a secure reset link to <b>{user.email}</b>?
          </p>
        </ConfirmDialog>
      )}

      {dialog === 'resend' && (
        <ConfirmDialog
          title="Resend invitation"
          confirmLabel="Send email"
          busy={busy}
          error={actionError}
          onCancel={closeDialog}
          onConfirm={() => run(() => userService.resendInvitation(user.id))}
        >
          <p>
            Send a new invitation to <b>{user.email}</b>?
          </p>
        </ConfirmDialog>
      )}

      {dialog === 'toggle' && (
        <ConfirmDialog
          title={toggleLabel}
          confirmLabel="Confirm"
          danger={user.status !== 'INACTIVE'}
          busy={busy}
          error={actionError}
          onCancel={closeDialog}
          onConfirm={() =>
            run(() =>
              user.status === 'INACTIVE'
                ? userService.reactivate(user.id)
                : user.status === 'PENDING'
                  ? userService.cancelInvitation(user.id)
                  : userService.deactivate(user.id),
            )
          }
        >
          <p>
            Change access status while preserving historical data. Active sessions are invalidated.
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}

export default UserDetail;
