import { ArrowLeft, MailCheck, RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';

import AuthLayout from '../../../layouts/AuthLayout';
import Button from '../../../components/ui/Button';

function CheckEmailPage() {
  return (
    <AuthLayout variant="recovery">
      <div className="recovery-form recovery-confirmation">
        <div className="recovery-status-icon recovery-status-icon--email">
          <MailCheck size={36} strokeWidth={1.6} aria-hidden="true" />
        </div>

        <div className="recovery-form-heading">
          <span className="login-eyebrow">SECURE WORKSPACE ACCESS</span>

          <h2>Check your email</h2>

          <p>
            If an account exists for your email address, you will receive a password reset link.
          </p>
        </div>

        <div className="recovery-confirmation-info">
          <p>Didn't receive the email?</p>
          <span>Check your spam folder or request a new link.</span>
        </div>

        <Button type="button" fullWidth disabled>
          <span className="recovery-button-content">
            Resend email
            <RefreshCw size={16} aria-hidden="true" />
          </span>
        </Button>

        <Link to="/login" className="recovery-back-link">
          <ArrowLeft size={14} aria-hidden="true" />
          Back to login
        </Link>
      </div>
    </AuthLayout>
  );
}

export default CheckEmailPage;
