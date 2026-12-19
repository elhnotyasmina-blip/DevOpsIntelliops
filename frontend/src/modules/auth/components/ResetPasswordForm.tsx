import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import axios from 'axios';

import Input from '../../../components/ui/Input';
import Button from '../../../components/ui/Button';
import PasswordRequirements from './PasswordRequirements';

import { isPasswordValid } from '../utils/passwordValidation';
import { authService } from '../services/authService';
import type { ApiErrorResponse } from '../types/auth.types';
import { useAuthStore } from '../../../stores/auth.store';

function ResetPasswordForm() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const email = searchParams.get('email') ?? '';
  const token = searchParams.get('token') ?? '';

  const [password, setPassword] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');

  const [passwordError, setPasswordError] = useState('');
  const [confirmationError, setConfirmationError] = useState('');
  const [error, setError] = useState('');

  const [isLoading, setIsLoading] = useState(false);
  const [isInvalidToken, setIsInvalidToken] = useState(false);

  const hasResetParams = Boolean(email && token);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (isLoading || isInvalidToken) return;

    setPasswordError('');
    setConfirmationError('');
    setError('');

    if (!hasResetParams) {
      return;
    }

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
      await authService.resetPassword({
        email,
        token,
        password,
        password_confirmation: passwordConfirmation,
      });

      const { user, clearUser } = useAuthStore.getState();

      if (user?.email.toLowerCase() === email.toLowerCase()) {
        clearUser();
      }

      setPassword('');
      setPasswordConfirmation('');

      navigate('/reset-success', {
        replace: true,
        state: {
          resetSuccessful: true,
        },
      });
    } catch (error: unknown) {
      if (axios.isAxiosError<ApiErrorResponse>(error)) {
        switch (error.response?.status) {
          case 422: {
            const data = error.response.data;

            if (data.errors?.password?.length) {
              setPasswordError(data.errors.password[0]);
            } else if (data.errors?.password_confirmation?.length) {
              setConfirmationError(data.errors.password_confirmation[0]);
            } else if (
              data.errors?.token?.length ||
              data.errors?.email?.length ||
              data.message === 'Invalid or expired password reset token.'
            ) {
              setIsInvalidToken(true);
              setError('This password reset link is invalid or has expired.');
            } else {
              setError('Unable to reset your password. Please check your request.');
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
            setError('Unable to reset your password. Please try again.');
        }
      } else {
        setError('An unexpected error occurred.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="recovery-form">
      <div className="recovery-form-heading">
        <span className="login-eyebrow">SECURE WORKSPACE ACCESS</span>

        <h2>Reset password</h2>

        <p>Create a new password to secure your account.</p>
      </div>

      {!hasResetParams ? (
        <div className="recovery-form-heading">
          <p>This password reset link is incomplete.</p>

          <Link to="/forgot-password" className="recovery-back-link">
            Request a new reset link
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit}>
          <div className="recovery-form-fields">
            <div className="recovery-password-field">
              <Input
                label="New password"
                type="password"
                name="password"
                placeholder="Enter your new password"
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
              placeholder="Confirm your new password"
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
            <Link to="/forgot-password" className="recovery-back-link">
              Request a new reset link
            </Link>
          ) : (
            <Button type="submit" fullWidth isLoading={isLoading}>
              <span className="recovery-button-content">
                Reset password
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

export default ResetPasswordForm;
