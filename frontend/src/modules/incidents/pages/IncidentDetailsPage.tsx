import { useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  ShieldAlert,
  AlertTriangle,
  Activity,
  CheckCircle2,
  Clock3,
  Server,
  Bot,
} from 'lucide-react';
import './IncidentDetailsPage.css';

const incidents = [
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

function IncidentDetailsPage() {
  const { incidentId } = useParams();
  const navigate = useNavigate();

  const incident = incidents.find((item) => item.id === incidentId);

  if (!incident) {
    return (
      <main className="incident-details-page">
        <button
          className="incident-back-button"
          onClick={() => navigate('/app/incidents')}
        >
          <ArrowLeft size={16} />
          Back to incidents
        </button>
        <div className="incident-details-not-found">
          <h2>Incident not found</h2>
          <p>The requested incident does not exist.</p>
        </div>
      </main>
    );
  }

  const severityClass = incident.severity.toLowerCase();

  const SeverityIcon =
    incident.severity === 'Critical'
      ? ShieldAlert
      : incident.severity === 'High'
        ? AlertTriangle
        : incident.severity === 'Medium'
          ? Activity
          : CheckCircle2;

  return (
    <main className="incident-details-page">
      <button
        className="incident-back-button"
        onClick={() => navigate('/app/incidents')}
      >
        <ArrowLeft size={16} />
        Back to incidents
      </button>

      <header className="incident-details-header">
        <div>
          <span className="incidents-eyebrow">INCIDENT MANAGEMENT / DETAILS</span>
          <div className="incident-details-id">{incident.id}</div>
          <h1>{incident.title}</h1>
          <p>Review incident information, source and current status.</p>
        </div>
      </header>

      <section className="incident-details-overview">
        <div className="incident-details-main-card">
          <div className="incident-details-card-heading">
            <span className={`incident-severity-icon ${severityClass}`}>
              <SeverityIcon size={20} />
            </span>
            <div>
              <h2>Incident overview</h2>
              <p>General information about this incident.</p>
            </div>
          </div>

          <div className="incident-details-description">
            <span>Description</span>
            <p>{incident.description}</p>
          </div>

          <div className="incident-details-grid">
            <div>
              <span>Severity</span>
              <strong className={`incident-severity-badge ${severityClass}`}>
                {incident.severity}
              </strong>
            </div>
            <div>
              <span>Status</span>
              <strong>{incident.status}</strong>
            </div>
            <div>
              <span>Source</span>
              <strong>{incident.source}</strong>
            </div>
            <div>
              <span>Detected</span>
              <strong>{incident.detectedAt}</strong>
            </div>
            <div>
              <span>Environment</span>
              <strong>{incident.environment}</strong>
            </div>
            <div>
              <span>Service</span>
              <strong>{incident.service}</strong>
            </div>
          </div>
        </div>

        <aside className="incident-details-side-card">
          <h2>Incident information</h2>
          <div className="incident-detail-info-item">
            <Server size={17} />
            <div>
              <span>Source system</span>
              <strong>{incident.source}</strong>
            </div>
          </div>
          <div className="incident-detail-info-item">
            <Clock3 size={17} />
            <div>
              <span>Time since detection</span>
              <strong>{incident.detected}</strong>
            </div>
          </div>
          <div className="incident-detail-info-item">
            <Activity size={17} />
            <div>
              <span>Environment</span>
              <strong>{incident.environment}</strong>
            </div>
          </div>

          <button
            className="incident-details-agent-button"
            onClick={() => navigate('/app/notifications')}
          >
            <Bot size={17} />
            Consult agent
          </button>
        </aside>
      </section>
    </main>
  );
}

export default IncidentDetailsPage;
