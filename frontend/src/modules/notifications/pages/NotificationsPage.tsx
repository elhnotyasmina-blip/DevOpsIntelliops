
import { useMemo, useState } from 'react';
import {
  Bell,
  CheckCheck,
  Search,
  ShieldAlert,
  ClipboardCheck,
  Server,
  AlertCircle,
  Filter,
  ArrowUpRight,
  X,
} from 'lucide-react';
import './NotificationsPage.css';

type NotificationCategory = 'Security' | 'Incident' | 'Approval' | 'System';
type Criticality = 'Low' | 'Medium' | 'High' | 'Critical';
type Tab = 'All' | 'Unread' | 'Critical' | 'Approvals';
type Channel = 'All' | 'Email' | 'Teams' | 'Dashboard';

interface Notification {
  id: string;
  title: string;
  message: string;
  incident: string;
  category: NotificationCategory;
  criticality: Criticality;
  date: string;
  read: boolean;
  channel: Exclude<Channel, 'All'>;
}

const initialNotifications: Notification[] = [
  {
    id: 'NOT-001',
    title: 'Critical vulnerability requires review',
    message: 'CVE-2026-1842 detected in api-gateway 2.8.1',
    incident: 'INC-2847',
    category: 'Security',
    criticality: 'Critical',
    date: '2 min ago',
    read: false,
    channel: 'Dashboard',
  },
  {
    id: 'NOT-002',
    title: 'Production database response time elevated',
    message: 'Database response time exceeded the configured threshold.',
    incident: 'INC-2846',
    category: 'Incident',
    criticality: 'High',
    date: '14 min ago',
    read: false,
    channel: 'Teams',
  },
  {
    id: 'NOT-003',
    title: 'Approval required for deployment',
    message: 'A production deployment is waiting for your approval.',
    incident: 'INC-2845',
    category: 'Approval',
    criticality: 'High',
    date: '1 hr ago',
    read: false,
    channel: 'Email',
  },
  {
    id: 'NOT-004',
    title: 'Service successfully recovered',
    message: 'The monitoring service is operational again.',
    incident: 'INC-2844',
    category: 'System',
    criticality: 'Medium',
    date: '2 hrs ago',
    read: true,
    channel: 'Dashboard',
  },
  {
    id: 'NOT-005',
    title: 'Security incident detected',
    message: 'Unusual authentication activity detected on the API.',
    incident: 'INC-2843',
    category: 'Security',
    criticality: 'Critical',
    date: '3 hrs ago',
    read: true,
    channel: 'Teams',
  },
];

const tabs: Tab[] = ['All', 'Unread', 'Critical', 'Approvals'];

function NotificationsPage() {
  const [notifications, setNotifications] = useState(initialNotifications);
  const [activeTab, setActiveTab] = useState<Tab>('All');
  const [search, setSearch] = useState('');
  const [showFilters, setShowFilters] = useState(false);
  const [channelFilter, setChannelFilter] = useState<Channel>('All');
  const [selectedNotification, setSelectedNotification] =
    useState<Notification | null>(null);

  const unreadCount = notifications.filter((item) => !item.read).length;

  const filteredNotifications = useMemo(() => {
    return notifications.filter((item) => {
      const matchesTab =
        activeTab === 'All' ||
        (activeTab === 'Unread' && !item.read) ||
        (activeTab === 'Critical' && item.criticality === 'Critical') ||
        (activeTab === 'Approvals' && item.category === 'Approval');

      const query = search.toLowerCase();
      const matchesSearch =
        item.title.toLowerCase().includes(query) ||
        item.message.toLowerCase().includes(query) ||
        item.incident.toLowerCase().includes(query);

      const matchesChannel =
        channelFilter === 'All' || item.channel === channelFilter;

      return matchesTab && matchesSearch && matchesChannel;
    });
  }, [notifications, activeTab, search, channelFilter]);

  const markAllAsRead = () => {
    setNotifications((previous) =>
      previous.map((item) => ({ ...item, read: true })),
    );
  };

  const markAsRead = (id: string) => {
    setNotifications((previous) =>
      previous.map((item) =>
        item.id === id ? { ...item, read: true } : item,
      ),
    );
  };

  const openDetails = (notification: Notification) => {
    setSelectedNotification(notification);
    markAsRead(notification.id);
  };

  const categoryIcon = (category: NotificationCategory) => {
    switch (category) {
      case 'Security':
        return <ShieldAlert size={19} />;
      case 'Approval':
        return <ClipboardCheck size={19} />;
      case 'Incident':
        return <AlertCircle size={19} />;
      case 'System':
        return <Server size={19} />;
    }
  };

  return (
    <section className="notifications-page">
      <header className="notifications-header">
        <div>
          <span className="notifications-eyebrow">
            ACTIVITY / SIGNAL ROUTING
          </span>
          <h1>Notifications</h1>
          <p>Stay ahead of the signals that need your attention.</p>
        </div>

        <button
          className="notification-read-all"
          onClick={markAllAsRead}
          disabled={unreadCount === 0}
        >
          <CheckCheck size={18} />
          Mark all as read
        </button>
      </header>

      <div className="notifications-toolbar">
        <nav className="notifications-tabs" aria-label="Notification filters">
          {tabs.map((tab) => (
            <button
              key={tab}
              className={activeTab === tab ? 'active' : ''}
              onClick={() => setActiveTab(tab)}
            >
              {tab}
              {tab === 'Unread' && unreadCount > 0 && (
                <span className="tab-count">{unreadCount}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="notifications-toolbar-actions">
          <div className="notifications-search">
            <Search size={17} />
            <input
              type="search"
              placeholder="Search notifications..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>

          <button
            className={`notification-filter-button ${showFilters ? 'active' : ''}`}
            aria-label="Additional filters"
            aria-expanded={showFilters}
            onClick={() => setShowFilters((value) => !value)}
          >
            <Filter size={18} />
          </button>
        </div>
      </div>

      {showFilters && (
        <div className="notification-extra-filters">
          <label htmlFor="notification-channel">Channel</label>
          <select
            id="notification-channel"
            value={channelFilter}
            onChange={(event) =>
              setChannelFilter(event.target.value as Channel)
            }
          >
            <option value="All">All channels</option>
            <option value="Email">Email</option>
            <option value="Teams">Teams</option>
            <option value="Dashboard">Dashboard</option>
          </select>
        </div>
      )}

      <div className="notifications-list-header">
        <div>
          <h2>Recent activity</h2>
          <span>
            {filteredNotifications.length} notifications
          </span>
        </div>
        <span className="unread-counter">
          {unreadCount} unread
        </span>
      </div>

      <div className="notifications-list">
        {filteredNotifications.length === 0 ? (
          <div className="notifications-empty">
            <Bell size={28} />
            <h3>No notifications found</h3>
            <p>Try another tab or change your search.</p>
          </div>
        ) : (
          filteredNotifications.map((notification) => (
            <article
              key={notification.id}
              className={`notification-row ${!notification.read ? 'unread' : ''}`}
            >
              <div className={`notification-category-icon ${notification.category.toLowerCase()}`}>
                {categoryIcon(notification.category)}
              </div>

              <div className="notification-content">
                <div className="notification-title-row">
                  <h3>{notification.title}</h3>
                  {!notification.read && (
                    <span className="unread-dot" title="Unread" />
                  )}
                </div>

                <p>{notification.message}</p>

                <div className="notification-meta">
                  <span>{notification.date}</span>
                  <span className="meta-separator">·</span>
                  <button
                    className="notification-incident-link"
                    onClick={() => openDetails(notification)}
                  >
                    {notification.incident}
                  </button>
                </div>
              </div>

              <div className="notification-row-actions">
                <span className={`criticality-badge ${notification.criticality.toLowerCase()}`}>
                  {notification.criticality}
                </span>

                {!notification.read && (
                  <button
                    className="notification-mark-read"
                    onClick={() => markAsRead(notification.id)}
                  >
                    Mark read
                  </button>
                )}

                <button
                  className="notification-details-button"
                  aria-label={`Open ${notification.title}`}
                  onClick={() => openDetails(notification)}
                >
                  <ArrowUpRight size={18} />
                </button>
              </div>
            </article>
          ))
        )}
      </div>

      {selectedNotification && (
        <div
          className="notification-modal-overlay"
          onClick={() => setSelectedNotification(null)}
        >
          <section
            className="notification-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="notification-modal-title"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="notification-modal-header">
              <div>
                <span>NOTIFICATION DETAILS</span>
                <h2 id="notification-modal-title">
                  {selectedNotification.title}
                </h2>
              </div>
              <button
                className="notification-modal-close"
                aria-label="Close details"
                onClick={() => setSelectedNotification(null)}
              >
                <X />
              </button>
            </div>

            <p className="notification-modal-message">
              {selectedNotification.message}
            </p>

            <div className="notification-details-grid">
              <div><span>Notification ID</span><strong>{selectedNotification.id}</strong></div>
              <div><span>Incident</span><strong>{selectedNotification.incident}</strong></div>
              <div><span>Category</span><strong>{selectedNotification.category}</strong></div>
              <div><span>Criticality</span><strong>{selectedNotification.criticality}</strong></div>
              <div><span>Channel</span><strong>{selectedNotification.channel}</strong></div>
              <div><span>Date</span><strong>{selectedNotification.date}</strong></div>
            </div>

            <div className="notification-modal-footer">
              <span className="read-confirmation">
                <CheckCheck size={16} /> Notification marked as read
              </span>
              <button onClick={() => setSelectedNotification(null)}>
                Close
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}

export default NotificationsPage;
