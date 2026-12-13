import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search,
  Download,
  Bot,
  ChevronDown,
  ChevronRight,
  Filter,
  X,
  ShieldAlert,
  AlertTriangle,
  Activity,
  CheckCircle2,
  Clock3,
} from 'lucide-react';
import './IncidentsPage.css';

type Severity = 'Critical' | 'High' | 'Medium' | 'Low';
type IncidentStatus =
  | 'Pending Approval'
  | 'Investigating'
  | 'Acknowledged'
  | 'New'
  | 'Resolved';

type Incident = {
  id: string;
  title: string;
  severity: Severity;
  source: string;
  status: IncidentStatus;
  detected: string;
  detectedAt: string;
  environment: string;
  service: string;
  description: string;
};

const initialIncidents: Incident[] = [
  {
    id: 'INC-2847',
    title: 'Critical vulnerability detected in API Gateway',
    severity: 'Critical',
    source: 'Trivy',
    status: 'Pending Approval',
    detected: '2 min ago',
    detectedAt: '2026-12-13 20:20',
    environment: 'Production',
    service: 'api-gateway',
    description: 'CVE-2026-1842 detected in api-gateway 2.8.1.',
  },
  {
    id: 'INC-2846',
    title: 'Production database response time elevated',
    severity: 'High',
    source: 'Prometheus',
    status: 'Investigating',
    detected: '14 min ago',
    detectedAt: '2026-12-13 20:08',
    environment: 'Production',
    service: 'database',
    description: 'Database response time is above the configured threshold.',
  },
  {
    id: 'INC-2845',
    title: 'Deployment pipeline failed',
    severity: 'High',
    source: 'GitLab CI',
    status: 'Acknowledged',
    detected: '1 hr ago',
    detectedAt: '2026-12-13 19:22',
    environment: 'Staging',
    service: 'deployment-pipeline',
    description: 'A deployment pipeline failed during the build stage.',
  },
  {
    id: 'INC-2844',
    title: 'Kubernetes pod restart detected',
    severity: 'Medium',
    source: 'Kubernetes',
    status: 'New',
    detected: '2 hrs ago',
    detectedAt: '2026-12-13 18:22',
    environment: 'Production',
    service: 'worker-service',
    description: 'Repeated pod restarts detected in the worker service.',
  },
  {
    id: 'INC-2843',
    title: 'Code quality threshold exceeded',
    severity: 'Medium',
    source: 'SonarQube',
    status: 'Investigating',
    detected: '3 hrs ago',
    detectedAt: '2026-12-13 17:22',
    environment: 'Development',
    service: 'web-frontend',
    description: 'The code quality gate did not meet the required threshold.',
  },
  {
    id: 'INC-2842',
    title: 'Jenkins build agent unavailable',
    severity: 'Low',
    source: 'Jenkins',
    status: 'Resolved',
    detected: '5 hrs ago',
    detectedAt: '2026-12-13 15:22',
    environment: 'Staging',
    service: 'jenkins-agent',
    description: 'The build agent became unavailable and was recovered.',
  },
];

const severityOptions: Severity[] = ['Critical', 'High', 'Medium', 'Low'];
const statusOptions: IncidentStatus[] = [
  'Pending Approval',
  'Investigating',
  'Acknowledged',
  'New',
  'Resolved',
];

function IncidentsPage() {
  const navigate = useNavigate();

  const [incidents] = useState(initialIncidents);
  const [search, setSearch] = useState('');
  const [severity, setSeverity] = useState('All');
  const [status, setStatus] = useState('All');
  const [source, setSource] = useState('All');
  const [environment, setEnvironment] = useState('All');
  const [showFilters, setShowFilters] = useState(false);

  const filteredIncidents = useMemo(() => {
    return incidents.filter((incident) => {
      const matchesSearch =
        incident.title.toLowerCase().includes(search.toLowerCase()) ||
        incident.id.toLowerCase().includes(search.toLowerCase());

      const matchesSeverity =
        severity === 'All' || incident.severity === severity;

      const matchesStatus = status === 'All' || incident.status === status;
      const matchesSource = source === 'All' || incident.source === source;
      const matchesEnvironment =
        environment === 'All' || incident.environment === environment;

      return (
        matchesSearch &&
        matchesSeverity &&
        matchesStatus &&
        matchesSource &&
        matchesEnvironment
      );
    });
  }, [incidents, search, severity, status, source, environment]);

  const exportCSV = () => {
    const headers = [
      'Incident',
      'Title',
      'Severity',
      'Source',
      'Status',
      'Detected',
    ];

    const rows = filteredIncidents.map((incident) => [
      incident.id,
      incident.title,
      incident.severity,
      incident.source,
      incident.status,
      incident.detectedAt,
    ]);

    const csv = [headers, ...rows]
      .map((row) =>
        row.map((value) => `"${String(value).replace(/"/g, '""')}"`).join(','),
      )
      .join('\n');

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'intelliops-incidents.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  const resetFilters = () => {
    setSeverity('All');
    setStatus('All');
    setSource('All');
    setEnvironment('All');
    setSearch('');
  };

  const handleConsultAgent = () => {
    navigate('/app/notifications');
  };

  return (
    <main className="incidents-page">
      <header className="incidents-header">
        <div>
          <span className="incidents-eyebrow">SECURITY / INCIDENT MANAGEMENT</span>
          <h1>Incidents</h1>
          <p>Monitor, investigate and manage security incidents across your infrastructure.</p>
        </div>

        <div className="incidents-header-actions">
          <button className="incident-secondary-button" onClick={exportCSV}>
            <Download size={16} />
            Export
          </button>
          <button className="incident-primary-button" onClick={handleConsultAgent}>
            <Bot size={17} />
            Consult agent
          </button>
        </div>
      </header>

      <section className="incidents-list-section">
        <div className="incidents-section-heading">
          <div>
            <h2>All incidents</h2>
            <p>Review and manage detected incidents.</p>
          </div>
          <span className="incidents-result-count">
            {filteredIncidents.length} incidents
          </span>
        </div>

        <div className="incidents-toolbar">
          <div className="incidents-search">
            <Search size={17} />
            <input
              type="search"
              placeholder="Search incidents by title or ID..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            {search && (
              <button
                className="incident-clear-search"
                onClick={() => setSearch('')}
                aria-label="Clear search"
              >
                <X size={15} />
              </button>
            )}
          </div>

          <div className="incidents-filter-group">
            <label className="incident-select">
              <span>Severity</span>
              <select value={severity} onChange={(event) => setSeverity(event.target.value)}>
                <option value="All">All levels</option>
                {severityOptions.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
              <ChevronDown size={14} />
            </label>

            <label className="incident-select">
              <span>Status</span>
              <select value={status} onChange={(event) => setStatus(event.target.value)}>
                <option value="All">All statuses</option>
                {statusOptions.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
              <ChevronDown size={14} />
            </label>

            <button
              className={`incident-filter-button ${showFilters ? 'active' : ''}`}
              onClick={() => setShowFilters(!showFilters)}
              aria-label="Additional filters"
              title="Additional filters"
            >
              <Filter size={16} />
              Filters
            </button>
          </div>
        </div>

        {showFilters && (
          <div className="incidents-extra-filters">
            <label className="incident-select">
              <span>Source</span>
              <select value={source} onChange={(event) => setSource(event.target.value)}>
                <option value="All">All sources</option>
                {[...new Set(incidents.map((item) => item.source))].map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
              <ChevronDown size={14} />
            </label>

            <label className="incident-select">
              <span>Environment</span>
              <select
                value={environment}
                onChange={(event) => setEnvironment(event.target.value)}
              >
                <option value="All">All environments</option>
                <option value="Production">Production</option>
                <option value="Staging">Staging</option>
                <option value="Development">Development</option>
              </select>
              <ChevronDown size={14} />
            </label>

            <button className="incident-reset-button" onClick={resetFilters}>
              Reset filters
            </button>
          </div>
        )}

        <div className="incidents-table-wrapper">
          <table className="incidents-table">
            <thead>
              <tr>
                <th>Incident</th>
                <th>Severity</th>
                <th>Source</th>
                <th>Status</th>
                <th>Detected</th>
                <th aria-label="Details"></th>
              </tr>
            </thead>
            <tbody>
              {filteredIncidents.map((incident) => (
                <tr
                  key={incident.id}
                  onClick={() => navigate(`/app/incidents/${incident.id}`)}
                  className="incident-table-row"
                >
                  <td>
                    <div className="incident-title-cell">
                      <span className={`incident-severity-icon ${incident.severity.toLowerCase()}`}>
                        {incident.severity === 'Critical' ? (
                          <ShieldAlert size={18} />
                        ) : incident.severity === 'High' ? (
                          <AlertTriangle size={18} />
                        ) : incident.severity === 'Medium' ? (
                          <Activity size={18} />
                        ) : (
                          <CheckCircle2 size={18} />
                        )}
                      </span>
                      <div>
                        <strong>{incident.title}</strong>
                        <span className="incident-id">{incident.id}</span>
                      </div>
                    </div>
                  </td>
                  <td>
                    <span className={`incident-severity-badge ${incident.severity.toLowerCase()}`}>
                      {incident.severity}
                    </span>
                  </td>
                  <td><span className="incident-source">{incident.source}</span></td>
                  <td>
                    <span className={`incident-status-badge ${incident.status.toLowerCase().replaceAll(' ', '-')}`}>
                      {incident.status}
                    </span>
                  </td>
                  <td>
                    <span className="incident-detected">
                      <Clock3 size={14} />
                      {incident.detected}
                    </span>
                  </td>
                  <td>
                    <button
                      className="incident-open-button"
                      aria-label={`Open ${incident.id}`}
                      onClick={(event) => {
                        event.stopPropagation();
                        navigate(`/app/incidents/${incident.id}`);
                      }}
                    >
                      <ChevronRight size={19} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {filteredIncidents.length === 0 && (
            <div className="incidents-empty-state">
              <Search size={25} />
              <strong>No incidents found</strong>
              <p>Try changing your search or filters.</p>
              <button onClick={resetFilters}>Clear filters</button>
            </div>
          )}
        </div>
      </section>
    </main>
  );
}

export default IncidentsPage;
