import { create } from 'zustand';

import type { User } from '../modules/auth/types/auth.types';

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated' | 'error';

interface AuthState {
  user: User | null;
  status: AuthStatus;
  setUser: (user: User) => void;
  clearUser: () => void;
  setLoading: () => void;
  setError: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  status: 'loading',

  setUser: (user) =>
    set({
      user,
      status: 'authenticated',
    }),

  clearUser: () =>
    set({
      user: null,
      status: 'unauthenticated',
    }),

  setLoading: () =>
    set({
      status: 'loading',
    }),

  setError: () =>
    set({
      status: 'error',
    }),
}));
