import { Navigate, Outlet } from 'react-router-dom';

import { useAuthStore } from '../stores/auth.store';

/**
 * Réservé aux administrateurs. À placer À L'INTÉRIEUR de <ProtectedRoute />.
 * Garde d'interface seulement : la vraie sécurité est le 403 renvoyé par le backend.
 */
function AdminRoute() {
  const user = useAuthStore((state) => state.user);

  if (user?.role?.toUpperCase() !== 'ADMIN') {
    return <Navigate to="/app/dashboard" replace />;
  }

  return <Outlet />;
}

export default AdminRoute;
