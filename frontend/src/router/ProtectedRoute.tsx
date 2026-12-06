import { Navigate, Outlet } from 'react-router-dom';

import { useAuthStore } from '../stores/auth.store';

function ProtectedRoute() {
  const status = useAuthStore((state) => state.status);

  if (status === 'unauthenticated') {
    return <Navigate to="/login" replace />;
  }

  if (status !== 'authenticated') {
    return null;
  }

  return <Outlet />;
}

export default ProtectedRoute;
