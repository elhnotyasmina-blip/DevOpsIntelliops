import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  Bell,
  Clock3,
  ExternalLink,
  GitBranch,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Workflow,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import {
  activityData,
  dashboardStats,
  recentIncidents,
  severityData,
  sourceHealth,
} from '../data/dashboardMockData';

import './DashboardPage.css';

type Period = keyof typeof activityData;

const severityClass = (severity: string) =>
  severity.toLowerCase();

function DashboardPage() {
  const navigate = useNavigate();
  const [period, setPeriod] = useState<Period>('7d');
  const [refreshing, setRefreshing] = useState(false);

  const totalIncidents = useMemo(
    () => severityData.reduce((sum, item) => sum + item.value, 0),
    [],
  );

  const handleRefresh = () => {
    setRefreshing(true);
    window.setTimeout(() => setRefreshing(false), 700);
  };

  const handleSeverityClick = (severity: string) => {
    navigate(`/app/incidents?severity=${severity.toLowerCase()}`);
  };

  return (
    <div className="dashboard-page">
      <div className="dashboard-heading">
        <div>
          <div className="dashboard-eyebrow">
            MONDAY, NOVEMBER 16, 2026
            <span className="eyebrow-dot" />
            ACME PRODUCTION
          </div>

          <h1>Good morning, Alex.</h1>

          <p className="dashboard-description">
            Here's what's happening across your infrastructure today.
          </p>
        </div>

        <div className="dashboard-header-actions">
          <button
            className="dashboard-button dashboard-button-secondary"
            onClick={() => navigate('/app/workflows')}
          >
            <Workflow size={16} />
            View workflow
          </button>

          <button
            className="dashboard-button dashboard-button-primary"
            onClick={() => navigate('/app/consultations/new')}
          >
            <Plus size={17} />
            New consultation
          </button>
        </div>
      </div>

      <section className="dashboard-stats">
        <article className="dashboard-stat-card">
          <div className="stat-card-top">
            <span>Events processed</span>
            <div className="stat-icon purple">
              <Activity size={19} />
            </div>
          </div>
          <div className="stat-value">
            {dashboardStats.eventsProcessed.toLocaleString()}
          </div>
          <div className="stat-footer">
            <span className="stat-trend positive">
              <ArrowUpRight size={15} />
              {dashboardStats.eventsGrowth}%
            </span>
            <span>vs. last week</span>
          </div>
          <div className="stat-sparkline">
            {[35, 55, 42, 75, 58, 90, 68, 100, 78, 92].map((height, i) => (
              <span key={i} style={{ height: `${height}%` }} />
            ))}
          </div>
        </article>

        <article className="dashboard-stat-card">
          <div className="stat-card-top">
            <span>Active incidents</span>
            <div className="stat-icon orange">
              <AlertTriangle size={19} />
            </div>
          </div>
          <div className="stat-value">
            {dashboardStats.activeIncidents}
          </div>
          <div className="stat-footer">
            <span className="stat-trend warning">
              +{dashboardStats.newIncidentsToday}
            </span>
            <span>new incidents today</span>
          </div>
          <div className="stat-sparkline orange-bars">
            {[45, 65, 40, 70, 55, 80, 65, 95, 75, 85].map((height, i) => (
              <span key={i} style={{ height: `${height}%` }} />
            ))}
          </div>
        </article>

        <article className="dashboard-stat-card">
          <div className="stat-card-top">
            <span>Critical incidents</span>
            <div className="stat-icon red">
              <ShieldAlert size={19} />
            </div>
          </div>
          <div className="stat-value">
            {dashboardStats.criticalIncidents}
          </div>
          <div className="stat-footer">
            <span className="stat-trend negative">
              <ArrowUpRight size={15} />
              Requires attention
            </span>
          </div>
          <div className="stat-sparkline red-bars">
            {[25, 45, 35, 65, 50, 75, 55, 90, 65, 80].map((height, i) => (
              <span key={i} style={{ height: `${height}%` }} />
            ))}
          </div>
        </article>

        <article
          className="dashboard-stat-card clickable-stat"
          onClick={() => navigate('/app/approvals')}
          onKeyDown={(event) => {
            if (event.key === 'Enter') navigate('/app/approvals');
          }}
          role="button"
          tabIndex={0}
        >
          <div className="stat-card-top">
            <span>Pending approvals</span>
            <div className="stat-icon blue">
              <Bell size={19} />
            </div>
          </div>
          <div className="stat-value">
            {dashboardStats.pendingApprovals}
          </div>
          <div className="stat-footer">
            <span className="stat-trend warning">
              <Clock3 size={14} />
              {dashboardStats.oldestApproval}
            </span>
            <span>oldest pending</span>
          </div>
          <div className="stat-sparkline blue-bars">
            {[60, 45, 70, 55, 85, 60, 75, 95, 65, 80].map((height, i) => (
              <span key={i} style={{ height: `${height}%` }} />
            ))}
          </div>
        </article>
      </section>

      <section className="dashboard-chart-grid">
        <article className="dashboard-panel activity-panel">
          <div className="panel-heading">
            <div>
              <h2>Event activity</h2>
              <p>Events and incidents over time</p>
            </div>

            <div className="period-selector">
              {(['24h', '7d', '30d'] as Period[]).map((item) => (
                <button
                  key={item}
                  className={period === item ? 'active' : ''}
                  onClick={() => setPeriod(item)}
                >
                  {item}
                </button>
              ))}
            </div>
          </div>

          <div className="chart-legend">
            <span><i className="legend-events" /> Events</span>
            <span><i className="legend-incidents" /> Incidents</span>
          </div>

          <div className="activity-chart">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={activityData[period]}
                margin={{ top: 10, right: 10, left: -15, bottom: 0 }}
              >
                <defs>
                  <linearGradient id="eventsGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#a855f7" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#a855f7" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="incidentsGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#ec4899" stopOpacity={0.2} />
                    <stop offset="95%" stopColor="#ec4899" stopOpacity={0} />
                  </linearGradient>
                </defs>

                <CartesianGrid
                  stroke="rgba(255,255,255,0.07)"
                  vertical={false}
                  strokeDasharray="4 5"
                />

                <XAxis
                  dataKey="time"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#858596', fontSize: 11 }}
                  dy={10}
                />

                <YAxis
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#858596', fontSize: 11 }}
                />

                <Tooltip
                  contentStyle={{
                    background: '#242432',
                    border: '1px solid rgba(255,255,255,.12)',
                    borderRadius: 10,
                    color: '#fff',
                  }}
                />

                <Area
                  type="monotone"
                  dataKey="events"
                  name="Events"
                  stroke="#a855f7"
                  strokeWidth={2.5}
                  fill="url(#eventsGradient)"
                  activeDot={{ r: 5 }}
                />

                <Area
                  type="monotone"
                  dataKey="incidents"
                  name="Incidents"
                  stroke="#ec4899"
                  strokeWidth={2}
                  strokeDasharray="5 5"
                  fill="url(#incidentsGradient)"
                  activeDot={{ r: 4 }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </article>

        <article className="dashboard-panel severity-panel">
          <div className="panel-heading">
            <div>
              <h2>Incident severity</h2>
              <p>Distribution by severity level</p>
            </div>
            <button
              className="icon-button"
              title="View incidents"
              onClick={() => navigate('/app/incidents')}
            >
              <ExternalLink size={16} />
            </button>
          </div>

          <div className="severity-chart">
            <div className="donut-container">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={severityData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius="69%"
                    outerRadius="92%"
                    paddingAngle={4}
                    stroke="none"
                    onClick={(entry) => {
                      if (entry.name) handleSeverityClick(entry.name);
                    }}
                  >
                    {severityData.map((entry) => (
                      <Cell
                        key={entry.name}
                        fill={entry.color}
                        cursor="pointer"
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      background: '#242432',
                      border: '1px solid rgba(255,255,255,.12)',
                      borderRadius: 10,
                      color: '#fff',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>

              <div className="donut-center">
                <strong>{totalIncidents}</strong>
                <span>Total</span>
              </div>
            </div>

            <div className="severity-legend">
              {severityData.map((item) => (
                <button
                  key={item.name}
                  className="severity-legend-item"
                  onClick={() => handleSeverityClick(item.name)}
                >
                  <span className="severity-name">
                    <i style={{ background: item.color }} />
                    {item.name}
                  </span>
                  <strong>{item.value}</strong>
                  <span className="severity-percent">
                    {Math.round((item.value / totalIncidents) * 100)}%
                  </span>
                </button>
              ))}
            </div>
          </div>
        </article>
      </section>

      <section className="dashboard-bottom-grid">
        <article className="dashboard-panel incidents-panel">
          <div className="panel-heading">
            <div>
              <h2>Recent incidents</h2>
              <p>Latest security and infrastructure alerts</p>
            </div>
            <button
              className="text-link"
              onClick={() => navigate('/app/incidents')}
            >
              View all <ArrowRight size={15} />
            </button>
          </div>

          <div className="incident-list">
            {recentIncidents.map((incident) => (
              <div className="incident-row" key={incident.id}>
                <div className={`incident-severity-icon ${severityClass(incident.severity)}`}>
                  <AlertCircle size={17} />
                </div>

                <div className="incident-main">
                  <strong>{incident.title}</strong>
                  <span>{incident.id} <span className="incident-separator">·</span> {incident.source}</span>
                </div>

                <span className={`severity-badge ${severityClass(incident.severity)}`}>
                  {incident.severity}
                </span>

                <span className={`incident-status ${incident.status.toLowerCase()}`}>
                  {incident.status}
                </span>

                <span className="incident-time">
                  <Clock3 size={13} />
                  {incident.detected}
                </span>

                <button
                  className="icon-button incident-open"
                  aria-label={`Open ${incident.id}`}
                  onClick={() => navigate(`/app/incidents/${incident.id}`)}
                >
                  <ArrowRight size={16} />
                </button>
              </div>
            ))}
          </div>
        </article>

        <article className="dashboard-panel sources-panel">
          <div className="panel-heading">
            <div>
              <h2>Source health</h2>
              <p>Integration connection status</p>
            </div>
            <button
              className="icon-button"
              title="Refresh source status"
              onClick={handleRefresh}
            >
              <RefreshCw size={16} className={refreshing ? 'refresh-spin' : ''} />
            </button>
          </div>

          <div className="source-summary">
            <span><i className="source-dot connected" /> Connected</span>
            <span><i className="source-dot warning" /> Warning</span>
            <span><i className="source-dot disconnected" /> Disconnected</span>
          </div>

          <div className="source-list">
            {sourceHealth.map((source) => (
              <div className="source-row" key={source.name}>
                <div className="source-icon">
                  <GitBranch size={16} />
                </div>
                <div className="source-info">
                  <strong>{source.name}</strong>
                  <span>{source.type}</span>
                </div>
                <div className="source-sync">{source.sync}</div>
                <span className={`source-status ${source.status.toLowerCase()}`}>
                  <i />
                  {source.status}
                </span>
              </div>
            ))}
          </div>
        </article>
      </section>

      <div className="dashboard-footer">
        <span><ShieldCheck size={14} /> IntelliOps monitoring active</span>
        <span>Demo data · Last updated just now</span>
      </div>
    </div>
  );
}

export default DashboardPage;