import api, { initializeCsrf } from '../../../services/api';

import type { MessageResponse } from '../types/auth.types';

export interface ActivateAccountRequest {
  token: string;
  password: string;
  password_confirmation: string;
}

/** Nouveau fichier : n'oblige pas à modifier authService.ts de ta collègue. */
export const activationService = {
  // POST /v1/users/activate (route publique, UserInvitationController::activate)
  async activate(data: ActivateAccountRequest): Promise<MessageResponse> {
    await initializeCsrf();

    const response = await api.post<MessageResponse>('/v1/users/activate', data);

    return response.data;
  },
};
