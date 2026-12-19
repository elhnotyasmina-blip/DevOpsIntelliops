export const dashboardStats = {
  eventsProcessed: 24850,
  eventsGrowth: 12.8,
  activeIncidents: 18,
  newIncidentsToday: 5,
  criticalIncidents: 4,
  pendingApprovals: 7,
  oldestApproval: '2h 15m',
};

export const activityData = {
  '24h': [
    { time: '00:00', events: 120, incidents: 3 },
    { time: '04:00', events: 180, incidents: 5 },
    { time: '08:00', events: 260, incidents: 8 },
    { time: '12:00', events: 210, incidents: 4 },
    { time: '16:00', events: 340, incidents: 9 },
    { time: '20:00', events: 290, incidents: 6 },
  ],
  '7d': [
    { time: 'Mon', events: 1200, incidents: 12 },
    { time: 'Tue', events: 1800, incidents: 18 },
    { time: 'Wed', events: 1500, incidents: 10 },
    { time: 'Thu', events: 2300, incidents: 21 },
    { time: 'Fri', events: 1900, incidents: 15 },
    { time: 'Sat', events: 1100, incidents: 8 },
    { time: 'Sun', events: 2500, incidents: 19 },
  ],
  '30d': [
    { time: 'Week 1', events: 8500, incidents: 42 },
    { time: 'Week 2', events: 10200, incidents: 56 },
    { time: 'Week 3', events: 9300, incidents: 38 },
    { time: 'Week 4', events: 12400, incidents: 64 },
  ],
};

export const severityData = [
  { name: 'Critical', value: 4, color: '#ef4444' },
  { name: 'High', value: 7, color: '#f97316' },
  { name: 'Medium', value: 12, color: '#eab308' },
  { name: 'Low', value: 18, color: '#a855f7' },
];

export const recentIncidents = [
  {
    id: 'INC-2026-001',
    title: 'Critical vulnerability detected in production',
    severity: 'Critical',
    source: 'Trivy',
    status: 'Investigating',
    detected: '5 min ago',
  },
  {
    id: 'INC-2026-002',
    title: 'High CPU usage on production cluster',
    severity: 'High',
    source: 'Prometheus',
    status: 'Open',
    detected: '18 min ago',
  },
  {
    id: 'INC-2026-003',
    title: 'Pipeline security scan failed',
    severity: 'High',
    source: 'GitLab CI',
    status: 'Investigating',
    detected: '32 min ago',
  },
  {
    id: 'INC-2026-004',
    title: 'Container restart threshold exceeded',
    severity: 'Medium',
    source: 'Kubernetes',
    status: 'Resolved',
    detected: '1 hour ago',
  },
  {
    id: 'INC-2026-005',
    title: 'Suspicious application activity',
    severity: 'Low',
    source: 'Linux Logs',
    status: 'Open',
    detected: '2 hours ago',
  },
];

export const sourceHealth = [
  { name: 'GitLab CI', type: 'CI/CD', status: 'Connected', sync: 'Just now' },
  { name: 'Jenkins', type: 'CI/CD', status: 'Connected', sync: '2 min ago' },
  { name: 'SonarQube', type: 'Code Quality', status: 'Connected', sync: '5 min ago' },
  { name: 'Trivy', type: 'Security', status: 'Warning', sync: '12 min ago' },
  { name: 'Prometheus', type: 'Monitoring', status: 'Connected', sync: 'Just now' },
  { name: 'Docker', type: 'Containers', status: 'Connected', sync: '3 min ago' },
  { name: 'Kubernetes', type: 'Orchestration', status: 'Warning', sync: '15 min ago' },
  { name: 'Linux Logs', type: 'Logs', status: 'Disconnected', sync: '1 hour ago' },
  { name: 'OWASP ZAP', type: 'Security', status: 'Connected', sync: '8 min ago' },
];
