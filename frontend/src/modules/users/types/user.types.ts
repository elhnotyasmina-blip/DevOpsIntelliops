import type { MessageResponse } from '../../auth/types/auth.types';

export const ROLES = [
  'ADMIN',
  'BACKEND',
  'FRONTEND',
  'DEVOPS',
  'SECURITY',
  'SYSADMIN',
  'AI',
] as const;
export type Role = (typeof ROLES)[number];

export type UserStatus = 'ACTIVE' | 'PENDING' | 'INACTIVE';
export type ActivityPeriod = 'all' | '7d' | '30d' | '90d';
export type UserSort = 'recent' | 'name' | 'login';

/** Un utilisateur tel que renvoyé par l'API d'administration */
export interface ManagedUser {
  id: number;
  name: string;
  email: string;
  role: Role | null;
  status: UserStatus;
  created_at: string;
  last_login_at: string | null;
  // Champs absents de la LISTE du backend (UserListResource) : optionnels, présents dans le détail ou à demander au backend
  activated_at?: string | null;
  has_activated?: boolean;
  created_by?: { id: number; name: string } | null;
  /** À demander au backend : pas encore dans UserDetailResource */
  invitation_expires_at?: string | null;
  /** À demander au backend : true = dernier admin actif, rôle et statut non modifiables */
  is_protected?: boolean;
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
  /** Obligatoire à l'invitation ; à l'édition, absent = rôle inchangé (le backend refuse null) */
  role?: Role;
}

export interface UserMutationResponse extends MessageResponse {
  user: ManagedUser;
}

export interface ActivityResponse {
  stats: { approved: number; rejected: number; incidents_updated: number | null };
  history: { text: string; date: string }[];
}

/** Contrat commun du service réel (axios) et du service mock */
export interface UserService {
  list(params: UserListParams): Promise<UserListResponse>;
  get(id: number): Promise<ManagedUser>;
  create(payload: UserPayload): Promise<UserMutationResponse>;
  update(id: number, payload: UserPayload): Promise<UserMutationResponse>;
  deactivate(id: number): Promise<UserMutationResponse>;
  reactivate(id: number): Promise<UserMutationResponse>;
  cancelInvitation(id: number): Promise<UserMutationResponse>;
  resendInvitation(id: number): Promise<UserMutationResponse>;
  sendPasswordReset(id: number): Promise<MessageResponse>;
  activity(id: number, period: ActivityPeriod): Promise<ActivityResponse>;
  exportCsv(params: UserListParams): Promise<Blob>;
}
