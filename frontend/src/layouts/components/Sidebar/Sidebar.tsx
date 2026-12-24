import { NavLink } from 'react-router-dom';
import { ChevronLeft, ChevronRight, LoaderCircle, LogOut } from 'lucide-react';
import logo from '../../../assets/logos/intelliops-logo.svg';
import { getSidebarForRole } from './sidebar.config';
import type { Role } from './sidebar.config';
import './Sidebar.css';

type SidebarProps = {
  role: Role | null;
  userName: string;
  userTitle: string;

  /** Mobile : tiroir ouvert ou fermé */
  isOpen: boolean;
  onClose: () => void;

  /** Desktop : sidebar réduite ou non */
  isCollapsed: boolean;
  onToggleCollapse: () => void;

  /** Déconnexion */
  onLogout?: () => void;
  isLoggingOut?: boolean;

  /** Compteurs affichés à droite des éléments du menu */
  badges?: Record<string, number>;
};

function Sidebar({
  role,
  userName,
  userTitle,
  isOpen,
  onClose,
  isCollapsed,
  onToggleCollapse,
  onLogout,
  isLoggingOut = false,
  badges = {},
}: SidebarProps) {
  const sections = getSidebarForRole(role);

  const initials = userName
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <>
      <button
        type="button"
        className={`sidebar-overlay ${isOpen ? 'sidebar-overlay--visible' : ''}`}
        onClick={onClose}
        aria-label="Close sidebar"
        disabled={!isOpen}
      />

      <aside
        className={[
          'sidebar',
          isOpen ? 'sidebar--open' : '',
          isCollapsed ? 'sidebar--collapsed' : '',
        ].join(' ')}
      >
        {/* Bouton collapse / expand */}
        <button
          type="button"
          className="sidebar-toggle"
          onClick={onToggleCollapse}
          aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {isCollapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>

        {/* Logo et identité visuelle */}
        <div className="sidebar-brand">
          <img src={logo} alt="IntelliOps" className="sidebar-logo" />

          <span className="sidebar-brand-name">
            Intelli<span>Ops</span>
          </span>
        </div>

        {/* Navigation */}
        <nav className="sidebar-nav">
          {sections.map((section) => (
            <div key={section.title} className="sidebar-section">
              <span className="sidebar-section-title">{section.title}</span>

              {section.items.map(({ label, path, icon: Icon }) => (
                <NavLink
                  key={path}
                  to={path}
                  onClick={onClose}
                  title={isCollapsed ? label : undefined}
                  className={({ isActive }) =>
                    `sidebar-link ${isActive ? 'sidebar-link--active' : ''}`
                  }
                >
                  <Icon size={20} strokeWidth={1.6} />

                  <span className="sidebar-link-label">{label}</span>

                  {badges[path] ? <span className="sidebar-badge">{badges[path]}</span> : null}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        {/* Profil de l'utilisateur connecté */}
        <div className="sidebar-footer">
          <span className="sidebar-avatar">{initials}</span>

          <div className="sidebar-user">
            <span className="sidebar-user-name">{userName}</span>
            <span className="sidebar-user-title">{userTitle}</span>
          </div>

          {/* Bouton de déconnexion */}
          <button
            type="button"
            className="sidebar-logout"
            onClick={onLogout}
            disabled={isLoggingOut}
            aria-busy={isLoggingOut}
            aria-label={isLoggingOut ? 'Signing out' : 'Sign out'}
            title={isLoggingOut ? 'Signing out...' : 'Sign out'}
          >
            {isLoggingOut ? (
              <LoaderCircle size={20} strokeWidth={1.6} className="sidebar-logout-spinner" />
            ) : (
              <LogOut size={20} strokeWidth={1.6} />
            )}
          </button>
        </div>
      </aside>
    </>
  );
}

export default Sidebar;
