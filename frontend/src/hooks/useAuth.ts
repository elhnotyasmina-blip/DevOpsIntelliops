import { authService } from '../modules/auth/services/authService';
import type { LoginRequest } from '../modules/auth/types/auth.types';
import { useAuthStore } from '../stores/auth.store';

export function useAuth() {
  const user = useAuthStore((state) => state.user);
  const setUser = useAuthStore((state) => state.setUser);
  const clearUser = useAuthStore((state) => state.clearUser);

  const login = async (credentials: LoginRequest) => {
    const response = await authService.login(credentials);

    setUser(response.user);

    return response.user;
  };

  const logout = async () => {
    await authService.logout();

    clearUser();
  };

  return {
    user,
    isAuthenticated: user !== null,
    login,
    logout,
  };
}
