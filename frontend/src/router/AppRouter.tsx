import { Routes, Route, Navigate } from 'react-router-dom';

import AdminRoute from './AdminRoute';
import MainLayout from '../layouts/MainLayout';
import ProtectedRoute from './ProtectedRoute';

import LoginPage from '../modules/auth/pages/LoginPage';
import ForgotPasswordPage from '../modules/auth/pages/ForgotPasswordPage';
import ResetPasswordPage from '../modules/auth/pages/ResetPasswordPage';
import CheckEmailPage from '../modules/auth/pages/CheckEmailPage';
import ResetSuccessPage from '../modules/auth/pages/ResetSuccessPage';
import DashboardPage from '../modules/dashboard/pages/DashboardPage';
import IncidentsPage from '../modules/incidents/pages/IncidentsPage';
import ApprovalsPage from '../modules/approvals/pages/ApprovalsPage';
import UsersPage from '../modules/users/pages/UsersPage';
import ActivateAccountPage from '../modules/auth/pages/ActivateAccountPage';
//import WorkflowPage from '../modules/workflow/pages/WorkflowPage';
//import RunbooksPage from '../modules/runbooks/pages/RunbooksPage';
//import NotificationsPage from '../modules/notifications/pages/NotificationsPage';
//import IntegrationsPage from '../modules/integrations/pages/IntegrationsPage';
import AuditLogsPage from '../modules/audit/pages/AuditLogsPage';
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
      <Route path="/activate-account" element={<ActivateAccountPage />} />

      {/* Protected routes */}
      <Route element={<ProtectedRoute />}>
        <Route path="/app" element={<MainLayout />}>
          <Route index element={<Navigate to="dashboard" replace />} />

          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="incidents" element={<IncidentsPage />} />
          <Route path="approvals" element={<ApprovalsPage />} />
          <Route element={<AdminRoute />}>
            <Route path="users" element={<UsersPage />} />
            <Route path="audit" element={<AuditLogsPage />} />
          </Route>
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
