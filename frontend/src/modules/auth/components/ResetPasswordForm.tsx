import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight } from 'lucide-react';

import Input from '../../../components/ui/Input';
import Button from '../../../components/ui/Button';
import PasswordRequirements from './PasswordRequirements';

import { isPasswordValid } from '../utils/passwordValidation';

function ResetPasswordForm() {
  const [searchParams] = useSearchParams();

  const email = searchParams.get('email') ?? '';
  const token = searchParams.get('token') ?? '';

  const [password, setPassword] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');

  const [passwordError, setPasswordError] = useState('');
  const [confirmationError, setConfirmationError] = useState('');

  const hasResetParams = Boolean(email && token);

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    setPasswordError('');
    setConfirmationError('');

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

    // TODO: Integrate the reset password API.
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
                onChange={(event) => {
                  setPassword(event.target.value);
                  setPasswordError('');
                  setConfirmationError('');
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
              onChange={(event) => {
                setPasswordConfirmation(event.target.value);
                setConfirmationError('');
              }}
              error={confirmationError}
              required
            />
          </div>

          <Button type="submit" fullWidth>
            <span className="recovery-button-content">
              Reset password
              <ArrowRight size={16} />
            </span>
          </Button>
        </form>
      )}

      <Link to="/login" className="recovery-back-link">
        <ArrowLeft size={14} />
        Back to login
      </Link>
    </div>
  );
}

export default ResetPasswordForm;
