import api, { initializeCsrf } from '../../../services/api';

import type {
  LoginRequest,
  LoginResponse,
  ForgotPasswordRequest,
  ResetPasswordRequest,
  MessageResponse,
  MeResponse,
} from '../types/auth.types';

export const authService = {
  async login(credentials: LoginRequest): Promise<LoginResponse> {
    await initializeCsrf();

    const response = await api.post<LoginResponse>('/v1/users/login', credentials);

    return response.data;
  },

  async logout(): Promise<MessageResponse> {
    await initializeCsrf();

    const response = await api.post<MessageResponse>('/v1/users/logout');

    return response.data;
  },

  async me(): Promise<MeResponse> {
    const response = await api.get<MeResponse>('/v1/users/me');

    return response.data;
  },

  async forgotPassword(data: ForgotPasswordRequest): Promise<MessageResponse> {
    await initializeCsrf();

    const response = await api.post<MessageResponse>('/v1/users/forgot-password', data);

    return response.data;
  },

  async resetPassword(data: ResetPasswordRequest): Promise<MessageResponse> {
    await initializeCsrf();

    const response = await api.post<MessageResponse>('/v1/users/reset-password', data);

    return response.data;
  },
};
