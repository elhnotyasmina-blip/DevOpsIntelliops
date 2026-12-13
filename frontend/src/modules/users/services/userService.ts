import api, { initializeCsrf } from '../../../services/api';

import type { MessageResponse } from '../../auth/types/auth.types';
import type {
  ActivityPeriod,
  ActivityResponse,
  ManagedUser,
  UserListParams,
  UserListResponse,
  UserMutationResponse,
  UserPayload,
  UserService,
} from '../types/user.types';
import { mockUserService } from './userService.mock';

/** Forme renvoyée par le backend pour les actions : { message, data, invitation_sent? } */
interface BackendMutation {
  message: string;
  data: ManagedUser;
}

/** Adaptateur : le backend dit "data", les composants attendent "user". Un seul endroit à changer si ça bouge. */
function toMutation(body: BackendMutation): UserMutationResponse {
  return { message: body.message, user: body.data };
}

// Le backend (ListUsersRequest) attend sort_by + sort_direction ; l'interface a un seul menu de tri.
const SORTS = {
  recent: { sort_by: 'created_at', sort_direction: 'desc' },
  name: { sort_by: 'name', sort_direction: 'asc' },
  login: { sort_by: 'last_login_at', sort_direction: 'desc' },
} as const;

/** Traduit les filtres de l'interface en paramètres backend, sans les valeurs vides (?search=&role=...) */
function toBackendParams({ sort = 'recent', ...filters }: UserListParams) {
  return Object.fromEntries(
    Object.entries({ ...filters, ...SORTS[sort] }).filter(
      ([, value]) => value !== '' && value !== undefined,
    ),
  );
}

/** Forme exacte renvoyée par GET /v1/users (UserController::index) : "counts" et non "stats" */
interface BackendList {
  data: ManagedUser[];
  meta: UserListResponse['meta'];
  counts: UserListResponse['stats'];
}

/** Forme exacte de GET /v1/users/{id}/activity (UserActivityService) */
interface BackendActivity {
  data: {
    statistics: {
      approved_actions: number;
      rejected_actions: number;
      incidents_updated: number | null;
    };
  };
}

// Chaque appel correspond à une route de backend/app/Modules/Users/Routes/api.php
const realUserService: UserService = {
  async list(params: UserListParams): Promise<UserListResponse> {
    const response = await api.get<BackendList>('/v1/users', { params: toBackendParams(params) });
    const { data, meta, counts } = response.data;
    return { data, meta, stats: counts };
  },

  async get(id: number): Promise<ManagedUser> {
    const response = await api.get<{ data: ManagedUser }>(`/v1/users/${id}`);
    return response.data.data;
  },

  async create(payload: UserPayload): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.post<BackendMutation>('/v1/users', payload);
    return toMutation(response.data);
  },

  async update(id: number, payload: UserPayload): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.patch<BackendMutation>(`/v1/users/${id}`, payload);
    return toMutation(response.data);
  },

  async deactivate(id: number): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.post<BackendMutation>(`/v1/users/${id}/deactivate`);
    return toMutation(response.data);
  },

  async reactivate(id: number): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.post<BackendMutation>(`/v1/users/${id}/reactivate`);
    return toMutation(response.data);
  },

  async cancelInvitation(id: number): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.post<BackendMutation>(`/v1/users/${id}/cancel-invitation`);
    return toMutation(response.data);
  },

  async resendInvitation(id: number): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.post<BackendMutation>(`/v1/users/${id}/resend-invitation`);
    return toMutation(response.data);
  },

  async sendPasswordReset(id: number): Promise<MessageResponse> {
    await initializeCsrf();
    const response = await api.post<MessageResponse>(`/v1/users/${id}/send-password-reset`);
    return response.data;
  },

  async activity(id: number, period: ActivityPeriod): Promise<ActivityResponse> {
    const response = await api.get<BackendActivity>(`/v1/users/${id}/activity`, {
      params: { period },
    });
    const stats = response.data.data.statistics;
    return {
      stats: {
        approved: stats.approved_actions,
        rejected: stats.rejected_actions,
        incidents_updated: stats.incidents_updated,
      },
      // TODO : l'historique vient de UserAccountHistory (module Audit) dont la forme n'est pas encore connue
      history: [],
    };
  },

  async exportCsv(params: UserListParams): Promise<Blob> {
    const response = await api.get<Blob>('/v1/users/export', {
      params: toBackendParams(params),
      responseType: 'blob',
    });
    return response.data;
  },
};

// VITE_USE_MOCK_USERS=true dans .env => données simulées, sans backend
const useMock = import.meta.env.VITE_USE_MOCK_USERS === 'true';

export const userService: UserService = useMock ? mockUserService : realUserService;
