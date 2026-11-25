import { ArrowRight, ShieldCheck } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import AuthLayout from '../../../layouts/AuthLayout';
import Button from '../../../components/ui/Button';

function ResetSuccessPage() {
  const navigate = useNavigate();

  return (
    <AuthLayout variant="recovery">
      <div className="recovery-form recovery-confirmation">
        <div className="recovery-status-icon recovery-status-icon--success">
          <ShieldCheck size={36} strokeWidth={1.6} aria-hidden="true" />
        </div>

        <div className="recovery-form-heading">
          <span className="login-eyebrow">SECURE WORKSPACE ACCESS</span>

          <h2>Password reset successful</h2>

          <p>
            Your password has been successfully updated. You can now sign in with your new password.
          </p>
        </div>

        <div className="recovery-confirmation-info">
          <p>Ready to get back to work?</p>
          <span>Sign in to access your IntelliOps workspace.</span>
        </div>

        <Button type="button" fullWidth onClick={() => navigate('/login', { replace: true })}>
          <span className="recovery-button-content">
            Sign in
            <ArrowRight size={16} aria-hidden="true" />
          </span>
        </Button>
      </div>
    </AuthLayout>
  );
}

export default ResetSuccessPage;
