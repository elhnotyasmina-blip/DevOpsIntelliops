import { useEffect, useState } from 'react';
import { ArrowLeft, Clock, MailCheck, RefreshCw } from 'lucide-react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import axios from 'axios';

import AuthLayout from '../../../layouts/AuthLayout';
import Button from '../../../components/ui/Button';

import { authService } from '../services/authService';

const RESEND_DELAY = 60;

interface CheckEmailState {
  email?: string;
}

function CheckEmailPage() {
  const location = useLocation();

  const state = location.state as CheckEmailState | null;
  const email = state?.email ?? '';

  const [resendAvailableAt, setResendAvailableAt] = useState(
    () => Date.now() + RESEND_DELAY * 1000,
  );

  const [remainingSeconds, setRemainingSeconds] = useState(RESEND_DELAY);
  const [isLoading, setIsLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const updateCountdown = () => {
      const remaining = Math.max(0, Math.ceil((resendAvailableAt - Date.now()) / 1000));

      setRemainingSeconds(remaining);
    };

    updateCountdown();

    const interval = window.setInterval(updateCountdown, 1000);

    return () => window.clearInterval(interval);
  }, [resendAvailableAt]);

  const startCooldown = () => {
    setRemainingSeconds(RESEND_DELAY);
    setResendAvailableAt(Date.now() + RESEND_DELAY * 1000);
  };

  const handleResend = async () => {
    if (!email || isLoading || remainingSeconds > 0) return;

    setIsLoading(true);
    setSuccessMessage('');
    setError('');

    try {
      await authService.forgotPassword({ email });

      setSuccessMessage('Your request has been processed.');
      startCooldown();
    } catch (error: unknown) {
      if (axios.isAxiosError(error)) {
        switch (error.response?.status) {
          case 429:
            setError('Too many requests. Please try again later.');
            startCooldown();
            break;

          case 403:
          case 419:
            setError('Session initialization failed. Please try again.');
            break;

          default:
            setError('Unable to resend the email. Please try again.');
        }
      } else {
        setError('An unexpected error occurred.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  if (!email) {
    return <Navigate to="/forgot-password" replace />;
  }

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

        {successMessage && (
          <div className="recovery-feedback recovery-feedback--success" role="status">
            {successMessage}
          </div>
        )}

        {error && (
          <div className="recovery-feedback recovery-feedback--error" role="alert">
            {error}
          </div>
        )}

        <Button
          type="button"
          fullWidth
          isLoading={isLoading}
          disabled={remainingSeconds > 0 || isLoading}
          onClick={handleResend}
        >
          <span className="recovery-button-content">
            {remainingSeconds > 0 ? (
              <>
                Resend email in {remainingSeconds}s
                <Clock size={16} aria-hidden="true" />
              </>
            ) : (
              <>
                Resend email
                <RefreshCw size={16} aria-hidden="true" />
              </>
            )}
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
