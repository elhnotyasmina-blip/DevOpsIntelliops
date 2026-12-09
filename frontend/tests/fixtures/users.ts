import type { User } from '../../src/modules/auth/types/auth.types';
import type { ManagedUser, UserListResponse } from '../../src/modules/users/types/user.types';

/** Un utilisateur tel que renvoyé par le backend (valeurs réalistes, surchargeables). */
export function makeUser(overrides: Partial<ManagedUser> = {}): ManagedUser {
  return {
    id: 1,
    name: 'Sarah Martin',
    email: 'sarah@intelliops.local',
    role: 'SECURITY',
    status: 'ACTIVE',
    created_at: '2026-11-01T10:00:00.000Z',
    last_login_at: '2026-12-01T09:00:00.000Z',
    activated_at: '2026-11-02T10:00:00.000Z',
    is_protected: false,
    ...overrides,
  };
}

/** L'utilisateur connecté, tel que le stocke auth.store (pas un ManagedUser). */
export function makeAuthUser(overrides: Partial<User> = {}): User {
  return {
    id: 99,
    name: 'Admin Test',
    email: 'admin@intelliops.local',
    role: 'ADMIN',
    email_verified_at: null,
    created_at: null,
    updated_at: null,
    ...overrides,
  };
}

/** Réponse de la liste (déjà au format du frontend : meta + stats). */
export function makeListResponse(
  data: ManagedUser[],
  overrides: Partial<UserListResponse> = {},
): UserListResponse {
  return {
    data,
    meta: { current_page: 1, last_page: 1, per_page: 10, total: data.length },
    stats: { total: data.length, active: data.length, pending: 0, inactive: 0 },
    ...overrides,
  };
}
