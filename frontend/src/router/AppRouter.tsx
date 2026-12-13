import { Routes, Route, Navigate } from 'react-router-dom';

import MainLayout from '../layouts/MainLayout';
import ProtectedRoute from './ProtectedRoute';

import LoginPage from '../modules/auth/pages/LoginPage';
import ForgotPasswordPage from '../modules/auth/pages/ForgotPasswordPage';
import ResetPasswordPage from '../modules/auth/pages/ResetPasswordPage';
import CheckEmailPage from '../modules/auth/pages/CheckEmailPage';
import ResetSuccessPage from '../modules/auth/pages/ResetSuccessPage';
import DashboardPage from '../modules/dashboard/pages/DashboardPage';
import IncidentsPage from '../modules/incidents/pages/IncidentsPage';
import IncidentDetailsPage from '../modules/incidents/pages/IncidentDetailsPage';
import ApprovalsPage from '../modules/approvals/pages/ApprovalsPage';
//import WorkflowPage from '../modules/workflow/pages/WorkflowPage';
//import RunbooksPage from '../modules/runbooks/pages/RunbooksPage';
import NotificationsPage from '../modules/notifications/pages/NotificationsPage';
//import IntegrationsPage from '../modules/integrations/pages/IntegrationsPage';
//import AuditLogsPage from '../modules/audit/pages/AuditLogsPage';
//import UsersPage from '../modules/users/pages/UsersPage';
//import SettingsPage from '../modules/settings/pages/SettingsPage';
//import ProfilePage from '../modules/profile/pages/ProfilePage';

function AppRouter() {
  return (
    <Routes>
      {/* Public routes */}
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/check-email" element={<CheckEmailPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/reset-success" element={<ResetSuccessPage />} />

      {/* Protected routes */}
      <Route element={<ProtectedRoute />}>
        <Route path="/app" element={<MainLayout />}>
          <Route index element={<Navigate to="dashboard" replace />} />

          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="incidents" element={<IncidentsPage />} />
          <Route path="incidents/:incidentId" element={<IncidentDetailsPage />} />
          <Route path="approvals" element={<ApprovalsPage />} />
          <Route path="notifications" element={<NotificationsPage />} />

          {/* URL inconnue sous /app */}
          <Route path="*" element={<Navigate to="/app/dashboard" replace />} />
        </Route>
      </Route>

      {/* Default routes */}
      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}

export default AppRouter;
