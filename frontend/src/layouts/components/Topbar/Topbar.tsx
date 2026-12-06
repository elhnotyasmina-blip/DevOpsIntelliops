import { Link } from 'react-router-dom';
import { Bell, Menu } from 'lucide-react';
import './Topbar.css';

type TopbarProps = {
  title: string;
  userName: string;
  /** Affiche la pastille violette sur la cloche quand il y a des notifications non lues */
  hasUnreadNotifications?: boolean;
  /** Mobile uniquement : ouvre le tiroir de la sidebar */
  onMenuClick: () => void;
};

function Topbar({ userName, hasUnreadNotifications = true, onMenuClick }: TopbarProps) {
  const initials = userName
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <header className="topbar">
      <div className="topbar-left">
        {/* Visible seulement sur mobile (la sidebar est cachée) */}
        <button type="button" className="topbar-menu" onClick={onMenuClick} aria-label="Open menu">
          <Menu size={20} />
        </button>
      </div>

      <div className="topbar-right">
        <Link
          to="/app/notifications"
          className="topbar-icon-button"
          aria-label="Open notifications"
        >
          <Bell size={18} />
          {hasUnreadNotifications && <span className="topbar-badge" />}
        </Link>

        <Link to="/app/profile" className="topbar-avatar" aria-label="Open profile">
          {initials}
        </Link>
      </div>
    </header>
  );
}

export default Topbar;
