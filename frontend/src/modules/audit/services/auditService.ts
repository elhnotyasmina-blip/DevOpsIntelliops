import api from '../../../services/api';

import type {
  AuditDetailResponse,
  AuditIntegrityResponse,
  AuditListParams,
  AuditListResponse,
  AuditLog,
} from '../types/audit.types';

const BASE_PATH = '/v1/audit';

export const auditService = {
  async list(
    params: AuditListParams = {},
    signal?: AbortSignal,
  ): Promise<AuditListResponse> {
    const response = await api.get<AuditListResponse>(
      `${BASE_PATH}/logs`,
      { params, signal },
    );

    return response.data;
  },

  async listAccessLogs(
    params: Omit<AuditListParams, 'action'> = {},
    signal?: AbortSignal,
  ): Promise<AuditListResponse> {
    const response = await api.get<AuditListResponse>(
      `${BASE_PATH}/access-logs`,
      { params, signal },
    );

    return response.data;
  },

  async getById(
    id: number,
    signal?: AbortSignal,
  ): Promise<AuditLog> {
    const response = await api.get<AuditDetailResponse>(
      `${BASE_PATH}/logs/${id}`,
      { signal },
    );

    return response.data.data;
  },

  async verifyIntegrity(
    signal?: AbortSignal,
  ): Promise<AuditIntegrityResponse> {
    const response = await api.get<AuditIntegrityResponse>(
      `${BASE_PATH}/verify`,
      { signal },
    );

    return response.data;
  },
};
