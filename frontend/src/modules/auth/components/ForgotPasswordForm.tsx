import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, Send } from 'lucide-react';
import axios from 'axios';

import Input from '../../../components/ui/Input';
import Button from '../../../components/ui/Button';

import { authService } from '../services/authService';
import type { ApiErrorResponse } from '../types/auth.types';

function ForgotPasswordForm() {
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [emailError, setEmailError] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (isLoading) return;

    setEmailError('');
    setError('');
    setIsLoading(true);

    try {
      const submittedEmail = email.trim();

      await authService.forgotPassword({
        email: submittedEmail,
      });

      navigate('/check-email', {
        replace: true,
        state: {
          email: submittedEmail,
        },
      });
    } catch (error: unknown) {
      if (axios.isAxiosError<ApiErrorResponse>(error)) {
        switch (error.response?.status) {
          case 422:
            setEmailError(
              error.response.data.errors?.email?.[0] ?? 'Please enter a valid email address.',
            );
            break;

          case 403:
          case 419:
            setError('Session initialization failed. Please try again.');
            break;

          case 429:
            setError('Too many requests. Please try again later.');
            break;

          default:
            setError('Unable to process your request. Please try again.');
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

        <h2>Forgot password?</h2>

        <p>Enter your email to reset your password.</p>
      </div>

      <form onSubmit={handleSubmit}>
        <div className="recovery-form-fields">
          <Input
            label="Email address"
            type="email"
            name="email"
            placeholder="name@company.com"
            autoComplete="email"
            value={email}
            maxLength={255}
            disabled={isLoading}
            error={emailError}
            onChange={(event) => {
              setEmail(event.target.value);
              setEmailError('');
              setError('');
            }}
            required
          />

          {error && (
            <div className="login-form-error" role="alert">
              {error}
            </div>
          )}
        </div>

        <Button type="submit" fullWidth isLoading={isLoading}>
          <span className="recovery-button-content">
            Send reset link
            <Send size={16} aria-hidden="true" />
          </span>
        </Button>
      </form>

      <Link to="/login" className="recovery-back-link">
        <ArrowLeft size={14} aria-hidden="true" />
        Back to login
      </Link>
    </div>
  );
}

export default ForgotPasswordForm;
