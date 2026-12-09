import axios from 'axios';
import { useAuthStore } from '../stores/auth.store';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '/api',
  withCredentials: true,
  withXSRFToken: true,
  xsrfCookieName: 'XSRF-TOKEN',
  xsrfHeaderName: 'X-XSRF-TOKEN',
  timeout: 15000,
  headers: {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
});

const publicAuthEndpoints = [
  '/v1/users/login',
  '/v1/users/forgot-password',
  '/v1/users/reset-password',
  '/sanctum/csrf-cookie',
  '/v1/users/activate',
];

api.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      const requestUrl = error.config?.url ?? '';

      const isPublicAuthRequest = publicAuthEndpoints.includes(requestUrl);

      const { status, clearUser } = useAuthStore.getState();

      if (!isPublicAuthRequest && status === 'authenticated') {
        clearUser();
      }
    }

    return Promise.reject(error);
  },
);

export async function initializeCsrf(): Promise<void> {
  await api.get('/sanctum/csrf-cookie', {
    baseURL: '/',
  });
}

export default api;
