import type {
  ActivityPeriod,
  ManagedUser,
  Role,
  UserListParams,
  UserService,
  UserStatus,
} from '../types/user.types';

const DAY = 86_400_000;
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString();
const inOneDay = () => new Date(Date.now() + DAY).toISOString();
const wait = (ms = 250) => new Promise((resolve) => setTimeout(resolve, ms));

type Seed = [string, string, Role | null, UserStatus, number | null];
const seeds: Seed[] = [
  ['System Administrator', 'admin', 'ADMIN', 'ACTIVE', 0],
  ['Sarah Martin', 'sarah', 'SECURITY', 'ACTIVE', 0],
  ['Adam Karim', 'adam', 'DEVOPS', 'ACTIVE', 1],
  ['Lina Bernard', 'lina', 'AI', 'PENDING', null],
  ['Yassine Amrani', 'yassine', 'SYSADMIN', 'INACTIVE', 9],
  ['Nora Ali', 'nora', 'SECURITY', 'ACTIVE', 1],
  ['Alex Laurent', 'alex', 'DEVOPS', 'PENDING', null],
  ['Maya Chen', 'maya', 'FRONTEND', 'ACTIVE', 2],
  ['Omar Idrissi', 'omar', 'BACKEND', 'ACTIVE', 3],
  ['Sam Lee', 'sam', 'AI', 'ACTIVE', 1],
  ['Noor Amine', 'noor', null, 'ACTIVE', 4],
  ['Alex Kim', 'alex.k', 'ADMIN', 'ACTIVE', 2],
];

let db: ManagedUser[] = seeds.map(([name, local, role, status, lastLogin], i) => ({
  id: i + 1,
  name,
  email: `${local}@intelliops.example`,
  role,
  status,
  created_at: ago(40 - i),
  activated_at: status === 'PENDING' ? null : ago(39 - i),
  last_login_at: lastLogin === null ? null : ago(lastLogin),
  invitation_expires_at: status === 'PENDING' ? (i === 3 ? ago(0.04) : inOneDay()) : null,
  is_protected: false,
}));

const history: Record<number, { text: string; date: string }[]> = {};
const log = (id: number, text: string) => {
  (history[id] ??= []).unshift({ text, date: new Date().toISOString() });
};

const isProtected = (user: ManagedUser): boolean => {
  const activeAdmins = db.filter((u) => u.role === 'ADMIN' && u.status === 'ACTIVE');
  return (
    user.id === 1 ||
    (user.role === 'ADMIN' && user.status === 'ACTIVE' && activeAdmins.length === 1)
  );
};
const view = (user: ManagedUser): ManagedUser => ({ ...user, is_protected: isProtected(user) });

const find = (id: number) => {
  const user = db.find((u) => u.id === id);
  if (!user) throw new Error('User not found');
  return user;
};

function filtered(params: UserListParams): ManagedUser[] {
  const q = (params.search ?? '').toLowerCase();
  return db
    .filter((u) => `${u.name} ${u.email}`.toLowerCase().includes(q))
    .filter(
      (u) => !params.role || (params.role === 'NONE' ? u.role === null : u.role === params.role),
    )
    .filter((u) => !params.status || u.status === params.status)
    .sort((a, b) => {
      if (params.sort === 'name') return a.name.localeCompare(b.name);
      if (params.sort === 'login')
        return (b.last_login_at ?? '').localeCompare(a.last_login_at ?? '');
      return b.created_at.localeCompare(a.created_at) || b.id - a.id;
    });
}

const periodDays = (period: ActivityPeriod) => (period === 'all' ? Infinity : parseInt(period, 10));

export const mockUserService: UserService = {
  async list(params) {
    await wait();
    const rows = filtered(params);
    const perPage = params.per_page ?? 10;
    const lastPage = Math.max(1, Math.ceil(rows.length / perPage));
    const page = Math.min(params.page ?? 1, lastPage);
    const count = (s: UserStatus) => db.filter((u) => u.status === s).length;
    return {
      data: rows.slice((page - 1) * perPage, page * perPage).map(view),
      meta: { current_page: page, last_page: lastPage, per_page: perPage, total: rows.length },
      stats: {
        total: db.length,
        active: count('ACTIVE'),
        pending: count('PENDING'),
        inactive: count('INACTIVE'),
      },
    };
  },

  async get(id) {
    await wait(150);
    return view(find(id));
  },

  async create(payload) {
    await wait();
    if (db.some((u) => u.email.toLowerCase() === payload.email.toLowerCase())) {
      // Simule une erreur de validation Laravel (422)
      throw Object.assign(new Error('Email already in use.'), {
        isAxiosError: true,
        response: {
          status: 422,
          data: { message: 'Email already in use.', errors: { email: ['Email already in use.'] } },
        },
      });
    }
    const user: ManagedUser = {
      id: Math.max(...db.map((u) => u.id)) + 1,
      name: payload.name,
      email: payload.email,
      role: payload.role ?? null,
      status: 'PENDING',
      created_at: new Date().toISOString(),
      activated_at: null,
      last_login_at: null,
      invitation_expires_at: inOneDay(),
      is_protected: false,
    };
    db = [user, ...db];
    log(user.id, 'Invitation sent · By Administrator');
    return { message: 'User created. Invitation email simulated.', user: view(user) };
  },

  async update(id, payload) {
    await wait();
    const user = find(id);
    const locked = isProtected(user);
    if (!locked && payload.role && user.role !== payload.role)
      log(id, `Role changed: ${user.role ?? 'none'} → ${payload.role}`);
    if (user.email !== payload.email) log(id, 'Email changed · By Administrator');
    if (user.name !== payload.name) log(id, 'Name updated · By Administrator');
    Object.assign(user, {
      name: payload.name,
      email: payload.email,
      role: locked ? user.role : (payload.role ?? user.role),
    });
    return { message: 'User information updated.', user: view(user) };
  },

  async deactivate(id) {
    await wait();
    const user = find(id);
    if (isProtected(user)) throw new Error('Protected administrator');
    user.status = 'INACTIVE';
    user.invitation_expires_at = null;
    log(id, 'Account deactivated');
    return { message: 'Account deactivated.', user: view(user) };
  },

  async reactivate(id) {
    await wait();
    const user = find(id);
    user.status = user.activated_at ? 'ACTIVE' : 'PENDING';
    user.invitation_expires_at = user.status === 'PENDING' ? inOneDay() : null;
    log(id, 'Account reactivated');
    return { message: 'Account reactivated.', user: view(user) };
  },

  async cancelInvitation(id) {
    await wait();
    const user = find(id);
    user.status = 'INACTIVE';
    user.invitation_expires_at = null;
    log(id, 'Invitation cancelled');
    return { message: 'Invitation cancelled.', user: view(user) };
  },

  async resendInvitation(id) {
    await wait();
    const user = find(id);
    user.invitation_expires_at = inOneDay();
    log(id, 'Invitation resent');
    return { message: 'Invitation resent. No real email sent.', user: view(user) };
  },

  async sendPasswordReset(id) {
    await wait();
    log(id, 'Password reset requested');
    return { message: 'Password reset link sent. No real email sent.' };
  },

  async activity(id, period) {
    await wait();
    const user = find(id);
    const limit = periodDays(period);
    const factor = period === 'all' ? 1 : Math.min(1, limit / 90);
    const seed = user.role && user.role !== 'ADMIN' ? id : 0;
    const events = [
      {
        text: user.status === 'PENDING' ? 'Invitation sent' : 'Account created',
        date: user.created_at,
      },
      ...(user.last_login_at ? [{ text: 'Successful login', date: user.last_login_at }] : []),
      ...(history[id] ?? []),
    ];
    return {
      stats: {
        approved: Math.round(((seed * 3) % 21) * factor),
        rejected: Math.round(((seed * 2) % 5) * factor),
        incidents_updated: Math.round(((seed * 5) % 16) * factor),
      },
      history: events
        .filter((e) => Date.now() - Date.parse(e.date) <= limit * DAY)
        .sort((a, b) => b.date.localeCompare(a.date)),
    };
  },

  async exportCsv(params) {
    await wait();
    const esc = (v: string | number | null | undefined) =>
      `"${String(v ?? '')
        .replace(/^[\s]*[=+\-@\t\r]/, (m) => `'${m}`)
        .replace(/"/g, '""')}"`;
    const header = [
      'ID',
      'Full name',
      'Email',
      'Role',
      'Status',
      'Created at',
      'Activated at',
      'Last login',
    ];
    const rows = filtered(params).map((u) => [
      u.id,
      u.name,
      u.email,
      u.role,
      u.status,
      u.created_at,
      u.activated_at,
      u.last_login_at,
    ]);
    const csv = [header, ...rows].map((r) => r.map(esc).join(',')).join('\r\n');
    return new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' });
  },
};
