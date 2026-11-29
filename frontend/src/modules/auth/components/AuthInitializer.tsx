import { useEffect } from 'react';
import type { ReactNode } from 'react';
import axios from 'axios';

import { authService } from '../services/authService';
import { useAuthStore } from '../../../stores/auth.store';

interface AuthInitializerProps {
  children: ReactNode;
}

let pendingRequest: ReturnType<typeof authService.me> | null = null;

function getCurrentUser() {
  if (!pendingRequest) {
    pendingRequest = authService.me().finally(() => {
      pendingRequest = null;
    });
  }

  return pendingRequest;
}

function AuthInitializer({ children }: AuthInitializerProps) {
  const status = useAuthStore((state) => state.status);
  const setUser = useAuthStore((state) => state.setUser);
  const clearUser = useAuthStore((state) => state.clearUser);
  const setLoading = useAuthStore((state) => state.setLoading);
  const setError = useAuthStore((state) => state.setError);

  useEffect(() => {
    if (status !== 'loading') return;

    let active = true;

    getCurrentUser()
      .then((response) => {
        if (active) {
          setUser(response.user);
        }
      })
      .catch((error: unknown) => {
        if (!active) return;

        if (axios.isAxiosError(error) && error.response?.status === 401) {
          clearUser();
        } else {
          setError();
        }
      });

    return () => {
      active = false;
    };
  }, [status, setUser, clearUser, setError]);

  if (status === 'loading') {
    return (
      <div className="auth-initializer" role="status">
        <span className="auth-initializer-spinner" aria-hidden="true" />
        <p>Checking your session...</p>
      </div>
    );
  }

  if (status === 'error') {
    return (
      <div className="auth-initializer">
        <h2>Unable to verify your session</h2>
        <p>Please check your connection and try again.</p>

        <button type="button" onClick={setLoading}>
          Try again
        </button>
      </div>
    );
  }

  return <>{children}</>;
}

export default AuthInitializer;
