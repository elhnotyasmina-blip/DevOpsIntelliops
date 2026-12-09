import { useEffect, useState } from 'react';

import UserDetail from '../components/UserDetail';
import UserForm from '../components/UserForm';
import { Avatar, StatusPill } from '../components/UserBadges';
import Button from '../../../components/ui/Button';
import { userService } from '../services/userService';
import { ROLES } from '../types/user.types';
import type {
  ManagedUser,
  UserListParams,
  UserListResponse,
  UserSort,
  UserStatus,
} from '../types/user.types';
import { formatDate, getErrorMessage } from '../utils/users.utils';
import '../users.css';

const PER_PAGE_OPTIONS = [10, 25, 50];

function UsersPage() {
  // Filtres
  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [role, setRole] = useState<UserListParams['role']>('');
  const [status, setStatus] = useState<UserStatus | ''>('');
  const [sort, setSort] = useState<UserSort>('recent');
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(10);

  // Données
  // Une réponse est rattachée à la requête (key) qui l'a produite :
  // si key != requête actuelle, on est en train de charger (pas besoin de setLoading dans l'effet)
  const [response, setResponse] = useState<{
    key: string;
    data?: UserListResponse;
    error?: string;
  } | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  // UI
  const [selected, setSelected] = useState<ManagedUser | null>(null);
  const [showInvite, setShowInvite] = useState(false);
  const [notice, setNotice] = useState('');

  const params: UserListParams = {
    search: debouncedSearch,
    role,
    status,
    sort,
    page,
    per_page: perPage,
  };

  // Attend 300 ms après la dernière frappe avant d'appeler l'API
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const requestKey = JSON.stringify([
    debouncedSearch,
    role,
    status,
    sort,
    page,
    perPage,
    reloadKey,
  ]);
  const loading = response?.key !== requestKey;
  const result = response?.data ?? null;
  const error = response?.key === requestKey ? (response.error ?? '') : '';

  // Charge la liste à chaque changement de filtre / page
  useEffect(() => {
    let cancelled = false;
    userService
      .list({ search: debouncedSearch, role, status, sort, page, per_page: perPage })
      .then((data) => !cancelled && setResponse({ key: requestKey, data }))
      .catch((err) => !cancelled && setResponse({ key: requestKey, error: getErrorMessage(err) }));
    return () => {
      cancelled = true;
    };
  }, [requestKey, debouncedSearch, role, status, sort, page, perPage]);

  async function handleExport() {
    try {
      const blob = await userService.exportCsv(params);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'intelliops-users.csv';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setNotice(getErrorMessage(err));
    }
  }

  // La liste ne contient pas tous les champs : on affiche la fiche tout de suite, puis on la complète avec GET /users/{id}
  function openUser(listUser: ManagedUser) {
    setNotice('');
    setSelected(listUser);
    userService
      .get(listUser.id)
      .then((full) => setSelected((current) => (current?.id === full.id ? full : current)))
      .catch((err) => setNotice(getErrorMessage(err)));
  }

  const noticeBlock = notice && (
    <div className="users-notice" role="status">
      {notice}
    </div>
  );

  if (selected) {
    return (
      <section className="users-page">
        {noticeBlock}
        <UserDetail
          user={selected}
          onBack={() => {
            setSelected(null);
            setNotice('');
            setReloadKey((k) => k + 1);
          }}
          onUserChange={setSelected}
          onNotice={setNotice}
        />
      </section>
    );
  }

  const meta = result?.meta;
  const stats = result?.stats;

  return (
    <section className="users-page">
      {noticeBlock}

      <div className="users-row users-head">
        <div>
          <h1>Users Management</h1>
          <div className="users-muted">Manage accounts, roles and access permissions.</div>
        </div>
        <div className="users-menu">
          <Button type="button" variant="secondary" onClick={handleExport}>
            ↓ Export CSV
          </Button>
          <Button type="button" variant="primary" onClick={() => setShowInvite(true)}>
            + Add user
          </Button>
        </div>
      </div>

      <div className="users-stats">
        {[
          ['Total users', stats?.total],
          ['Active', stats?.active],
          ['Pending', stats?.pending],
          ['Inactive', stats?.inactive],
        ].map(([label, value]) => (
          <div className="users-stat" key={label}>
            <span className="users-muted">{label}</span>
            <strong>{value ?? '—'}</strong>
          </div>
        ))}
      </div>

      <div className="users-panel">
        <div className="users-filters">
          <input
            className="users-input"
            placeholder="Search name or email..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            className="users-input users-input--auto"
            value={role}
            onChange={(e) => {
              setRole(e.target.value as UserListParams['role']);
              setPage(1);
            }}
          >
            <option value="">All roles</option>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
            <option value="NONE">No role</option>
          </select>
          <select
            className="users-input users-input--auto"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value as UserStatus | '');
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            <option value="ACTIVE">Active</option>
            <option value="PENDING">Pending</option>
            <option value="INACTIVE">Inactive</option>
          </select>
          <select
            className="users-input users-input--auto"
            value={sort}
            onChange={(e) => {
              setSort(e.target.value as UserSort);
              setPage(1);
            }}
          >
            <option value="recent">Newest first</option>
            <option value="name">Name A–Z</option>
            <option value="login">Last login</option>
          </select>
        </div>

        {error && <p className="users-error">{error}</p>}

        <div className="users-table-wrap" aria-busy={loading}>
          <table className="users-table">
            <thead>
              <tr>
                <th>User</th>
                <th>Role</th>
                <th>Status</th>
                <th>Last login</th>
              </tr>
            </thead>
            <tbody>
              {result?.data.map((u) => (
                <tr key={u.id}>
                  <td>
                    <div className="users-person">
                      <Avatar name={u.name} />
                      <div>
                        <button type="button" className="users-link" onClick={() => openUser(u)}>
                          {u.name}
                        </button>
                        <div className="users-muted">{u.email}</div>
                      </div>
                    </div>
                  </td>
                  <td>{u.role ?? 'No role'}</td>
                  <td>
                    <StatusPill status={u.status} />
                  </td>
                  <td>{formatDate(u.last_login_at)}</td>
                </tr>
              ))}
              {!loading && result?.data.length === 0 && (
                <tr>
                  <td colSpan={4}>No users found.</td>
                </tr>
              )}
              {loading && !result && (
                <tr>
                  <td colSpan={4}>Loading…</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="users-row users-pagination">
          <span className="users-muted">
            {meta?.total ?? 0} users · Page {meta?.current_page ?? 1}/{meta?.last_page ?? 1}
          </span>
          <div className="users-menu">
            <select
              className="users-input users-input--auto"
              value={perPage}
              onChange={(e) => {
                setPerPage(Number(e.target.value));
                setPage(1);
              }}
            >
              {PER_PAGE_OPTIONS.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              ‹
            </Button>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={!meta || page >= meta.last_page}
              onClick={() => setPage((p) => p + 1)}
            >
              ›
            </Button>
          </div>
        </div>
      </div>

      {showInvite && (
        <UserForm
          mode="invite"
          onClose={() => setShowInvite(false)}
          onSaved={(_user, message) => {
            setShowInvite(false);
            setNotice(message);
            setSearch('');
            setRole('');
            setStatus('');
            setSort('recent');
            setPage(1);
            setReloadKey((k) => k + 1);
          }}
        />
      )}
    </section>
  );
}

export default UsersPage;
