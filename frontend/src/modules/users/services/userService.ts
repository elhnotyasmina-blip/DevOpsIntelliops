import api, { initializeCsrf } from '../../../services/api';

import type { MessageResponse } from '../../auth/types/auth.types';
import type {
  ActivityPeriod,
  ActivityResponse,
  UserListParams,
  UserListResponse,
  UserMutationResponse,
  UserPayload,
  UserService,
} from '../types/user.types';
import { mockUserService } from './userService.mock';

/** Retire les filtres vides pour ne pas polluer l'URL (?search=&role=...) */
function cleanParams(params: UserListParams) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== '' && value !== undefined),
  );
}

const realUserService: UserService = {
  async list(params: UserListParams): Promise<UserListResponse> {
    const response = await api.get<UserListResponse>('/v1/users', { params: cleanParams(params) });
    return response.data;
  },

  async create(payload: UserPayload): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.post<UserMutationResponse>('/v1/users', payload);
    return response.data;
  },

  async update(id: number, payload: UserPayload): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.put<UserMutationResponse>(`/v1/users/${id}`, payload);
    return response.data;
  },

  async setStatus(id: number, status: 'active' | 'inactive'): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.patch<UserMutationResponse>(`/v1/users/${id}/status`, { status });
    return response.data;
  },

  async resendInvitation(id: number): Promise<UserMutationResponse> {
    await initializeCsrf();
    const response = await api.post<UserMutationResponse>(`/v1/users/${id}/resend-invitation`);
    return response.data;
  },

  async sendPasswordReset(id: number): Promise<MessageResponse> {
    await initializeCsrf();
    const response = await api.post<MessageResponse>(`/v1/users/${id}/password-reset`);
    return response.data;
  },

  async activity(id: number, period: ActivityPeriod): Promise<ActivityResponse> {
    const response = await api.get<ActivityResponse>(`/v1/users/${id}/activity`, { params: { period } });
    return response.data;
  },

  async exportCsv(params: UserListParams): Promise<Blob> {
    const response = await api.get<Blob>('/v1/users/export', {
      params: cleanParams(params),
      responseType: 'blob',
    });
    return response.data;
  },
};

// VITE_USE_MOCK_USERS=true dans .env => données simulées, sans backend
const useMock = import.meta.env.VITE_USE_MOCK_USERS === 'true';

export const userService: UserService = useMock ? mockUserService : realUserService;