import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, ShieldCheck } from 'lucide-react';
import axios from 'axios';

import Input from '../../../components/ui/Input';
import Button from '../../../components/ui/Button';
import PasswordRequirements from './PasswordRequirements';

import { isPasswordValid } from '../utils/passwordValidation';
import { activationService } from '../services/activationService';
import type { ApiErrorResponse } from '../types/auth.types';

function ActivateAccountForm() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  // Le lien de l'email contient uniquement ?token=... (UserInvitationNotification.php)
  const token = searchParams.get('token') ?? '';

  const [password, setPassword] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');

  const [passwordError, setPasswordError] = useState('');
  const [confirmationError, setConfirmationError] = useState('');
  const [error, setError] = useState('');

  const [isLoading, setIsLoading] = useState(false);
  const [isInvalidToken, setIsInvalidToken] = useState(false);
  const [isActivated, setIsActivated] = useState(false);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (isLoading || isInvalidToken || !token) return;

    setPasswordError('');
    setConfirmationError('');
    setError('');

    if (!isPasswordValid(password)) {
      setPasswordError('Please meet all password requirements.');
      return;
    }

    if (password !== passwordConfirmation) {
      setConfirmationError('Passwords do not match.');
      return;
    }

    setIsLoading(true);

    try {
      await activationService.activate({
        token,
        password,
        password_confirmation: passwordConfirmation,
      });

      setPassword('');
      setPasswordConfirmation('');
      setIsActivated(true);
    } catch (error: unknown) {
      if (axios.isAxiosError<ApiErrorResponse>(error)) {
        switch (error.response?.status) {
          case 422: {
            const data = error.response.data;

            if (
              data.errors?.token?.length ||
              data.message === 'Invalid or expired invitation token.'
            ) {
              setIsInvalidToken(true);
              setError('This invitation link is invalid or has expired.');
            } else if (data.errors?.password?.length) {
              setPasswordError(data.errors.password[0]);
            } else {
              setError('Unable to activate your account. Please check your request.');
            }

            break;
          }

          case 403:
          case 419:
            setError('Session initialization failed. Please try again.');
            break;

          case 429:
            setError('Too many requests. Please try again later.');
            break;

          default:
            setError('Unable to activate your account. Please try again.');
        }
      } else {
        setError('An unexpected error occurred.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  if (isActivated) {
    return (
      <div className="recovery-form recovery-confirmation">
        <div className="recovery-status-icon recovery-status-icon--success">
          <ShieldCheck size={36} strokeWidth={1.6} aria-hidden="true" />
        </div>

        <div className="recovery-form-heading">
          <span className="login-eyebrow">SECURE WORKSPACE ACCESS</span>

          <h2>Account activated</h2>

          <p>Your password has been set. You can now sign in to your IntelliOps workspace.</p>
        </div>

        <Button type="button" fullWidth onClick={() => navigate('/login', { replace: true })}>
          <span className="recovery-button-content">
            Sign in
            <ArrowRight size={16} aria-hidden="true" />
          </span>
        </Button>
      </div>
    );
  }

  return (
    <div className="recovery-form">
      <div className="recovery-form-heading">
        <span className="login-eyebrow">SECURE WORKSPACE ACCESS</span>

        <h2>Activate your account</h2>

        <p>Choose a password to finish setting up your account.</p>
      </div>

      {!token ? (
        <div className="recovery-form-heading">
          <p>
            This invitation link is incomplete. Please ask an administrator to send a new
            invitation.
          </p>
        </div>
      ) : (
        <form onSubmit={handleSubmit}>
          <div className="recovery-form-fields">
            <div className="recovery-password-field">
              <Input
                label="Password"
                type="password"
                name="password"
                placeholder="Choose your password"
                autoComplete="new-password"
                value={password}
                disabled={isLoading || isInvalidToken}
                onChange={(event) => {
                  setPassword(event.target.value);
                  setPasswordError('');
                  setConfirmationError('');
                  setError('');
                }}
                error={passwordError}
                required
              />

              <PasswordRequirements password={password} forceExpanded={Boolean(passwordError)} />
            </div>

            <Input
              label="Confirm password"
              type="password"
              name="password_confirmation"
              placeholder="Confirm your password"
              autoComplete="new-password"
              value={passwordConfirmation}
              disabled={isLoading || isInvalidToken}
              onChange={(event) => {
                setPasswordConfirmation(event.target.value);
                setConfirmationError('');
                setError('');
              }}
              error={confirmationError}
              required
            />

            {error && (
              <div className="login-form-error" role="alert">
                {error}
              </div>
            )}
          </div>

          {isInvalidToken ? (
            <p className="recovery-form-heading">
              Please ask an administrator to resend your invitation.
            </p>
          ) : (
            <Button type="submit" fullWidth isLoading={isLoading}>
              <span className="recovery-button-content">
                Activate account
                <ArrowRight size={16} aria-hidden="true" />
              </span>
            </Button>
          )}
        </form>
      )}

      <Link to="/login" className="recovery-back-link">
        <ArrowLeft size={14} aria-hidden="true" />
        Back to login
      </Link>
    </div>
  );
}

export default ActivateAccountForm;
