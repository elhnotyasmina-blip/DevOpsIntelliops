import { useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import axios from 'axios';

import Sidebar from './components/Sidebar/Sidebar';
import Topbar from './components/Topbar/Topbar';
import { getPageTitle } from './components/Sidebar/sidebar.config';
import { useAuth } from '../hooks/useAuth';
import { useAuthStore } from '../stores/auth.store';

import './MainLayout.css';

const COLLAPSED_KEY = 'intelliops:sidebar-collapsed';

// TODO: remplacer par les vraies valeurs (API).
const badges = { '/app/approvals': 3 };

function MainLayout() {
  const { user, logout } = useAuth();
  const clearUser = useAuthStore((state) => state.clearUser);

  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState('');

  // Mobile : tiroir ouvert / fermé
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);

  // Desktop : sidebar réduite ou non
  const [isCollapsed, setIsCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(COLLAPSED_KEY) === 'true';
    } catch {
      return false;
    }
  });

  const { pathname } = useLocation();

  const toggleCollapsed = () => {
    setIsCollapsed((previous) => {
      const next = !previous;

      try {
        localStorage.setItem(COLLAPSED_KEY, String(next));
      } catch {
        // stockage indisponible : on ignore
      }

      return next;
    });
  };

  const handleLogout = async () => {
    if (isLoggingOut) return;

    setIsLoggingOut(true);
    setLogoutError('');

    try {
      await logout();
    } catch (error: unknown) {
      if (axios.isAxiosError(error) && error.response?.status === 401) {
        clearUser();
      } else {
        setLogoutError('Unable to sign out. Please try again.');
      }
    } finally {
      setIsLoggingOut(false);
    }
  };

  if (!user) return null;

  return (
    <div className={`main-layout ${isCollapsed ? 'main-layout--collapsed' : ''}`}>
      <Sidebar
        role={user.role ?? null}
        userName={user.name}
        userTitle={user.email}
        badges={badges}
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        isCollapsed={isCollapsed}
        onToggleCollapse={toggleCollapsed}
        onLogout={handleLogout}
        isLoggingOut={isLoggingOut}
      />

      <div className="main-layout-body">
        <Topbar
          title={getPageTitle(pathname)}
          userName={user.name}
          onMenuClick={() => setIsDrawerOpen(true)}
        />

        <main className="main-layout-content">
          {logoutError && (
            <div className="main-layout-error" role="alert">
              {logoutError}
            </div>
          )}

          <Outlet />
        </main>
      </div>
    </div>
  );
}

export default MainLayout;
