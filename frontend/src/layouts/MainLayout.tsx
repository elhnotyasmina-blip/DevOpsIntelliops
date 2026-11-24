import { useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import Sidebar from './components/Sidebar/Sidebar';
import Topbar from './components/Topbar/Topbar';
import { getPageTitle } from './components/Sidebar/sidebar.config';
import type { Role } from './components/Sidebar/sidebar.config';
import './MainLayout.css';

const COLLAPSED_KEY = 'intelliops:sidebar-collapsed';

// TODO: remplacer par l'utilisateur réel (contexte d'authentification).
// Changez le rôle ici pour tester les différents menus.
const currentUser: { name: string; title: string; role: Role } = {
  name: 'Maya Singh',
  title: 'Operations lead',
  role: 'admin',
};

// TODO: remplacer par les vraies valeurs (API).
const badges = { '/app/approvals': 3 };

function MainLayout() {
  // Mobile : tiroir ouvert / fermé
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);

  // Desktop : sidebar réduite ou non (mémorisé entre les visites)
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

  const handleLogout = () => {
    // TODO: brancher la déconnexion.
  };

  return (
    <div className={`main-layout ${isCollapsed ? 'main-layout--collapsed' : ''}`}>
      <Sidebar
        role={currentUser.role}
        userName={currentUser.name}
        userTitle={currentUser.title}
        badges={badges}
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        isCollapsed={isCollapsed}
        onToggleCollapse={toggleCollapsed}
        onLogout={handleLogout}
      />

      <div className="main-layout-body">
        <Topbar
          title={getPageTitle(pathname)}
          userName={currentUser.name}
          onMenuClick={() => setIsDrawerOpen(true)}
        />

        <main className="main-layout-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export default MainLayout;
