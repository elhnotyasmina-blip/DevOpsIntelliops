import type { MessageResponse } from '../../auth/types/auth.types';

export const ROLES = ['ADMIN', 'BACKEND', 'FRONTEND', 'DEVOPS', 'SECURITY', 'SYSADMIN', 'AI'] as const;
export type Role = (typeof ROLES)[number];

export type UserStatus = 'active' | 'pending' | 'inactive';
export type ActivityPeriod = 'all' | '7' | '30' | '90';
export type UserSort = 'recent' | 'name' | 'login';

/** Un utilisateur tel que renvoyé par l'API d'administration */
export interface ManagedUser {
  id: number;
  name: string;
  email: string;
  role: Role | null;
  status: UserStatus;
  created_at: string;
  activated_at: string | null;
  last_login_at: string | null;
  invitation_expires_at: string | null;
  /** true = dernier admin actif : rôle et statut non modifiables (calculé par le backend) */
  is_protected: boolean;
}

export interface UserListParams {
  search?: string;
  role?: Role | 'NONE' | '';
  status?: UserStatus | '';
  sort?: UserSort;
  page?: number;
  per_page?: number;
}

export interface UserStats {
  total: number;
  active: number;
  pending: number;
  inactive: number;
}

export interface UserListResponse {
  data: ManagedUser[];
  meta: { current_page: number; last_page: number; per_page: number; total: number };
  stats: UserStats;
}

export interface UserPayload {
  name: string;
  email: string;
  role: Role | null;
}

export interface UserMutationResponse extends MessageResponse {
  user: ManagedUser;
}

export interface ActivityResponse {
  stats: { approved: number; rejected: number; incidents_updated: number };
  history: { text: string; date: string }[];
}

/** Contrat commun du service réel (axios) et du service mock */
export interface UserService {
  list(params: UserListParams): Promise<UserListResponse>;
  create(payload: UserPayload): Promise<UserMutationResponse>;
  update(id: number, payload: UserPayload): Promise<UserMutationResponse>;
  setStatus(id: number, status: 'active' | 'inactive'): Promise<UserMutationResponse>;
  resendInvitation(id: number): Promise<UserMutationResponse>;
  sendPasswordReset(id: number): Promise<MessageResponse>;
  activity(id: number, period: ActivityPeriod): Promise<ActivityResponse>;
  exportCsv(params: UserListParams): Promise<Blob>;
}