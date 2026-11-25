import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import axios from 'axios';

import Input from '../../../components/ui/Input';
import Button from '../../../components/ui/Button';
import { useAuth } from '../../../hooks/useAuth';

function LoginForm() {
  const navigate = useNavigate();
  const { login } = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (isLoading) return;

    setError('');
    setIsLoading(true);

    try {
      await login({ email, password });

      navigate('/app/dashboard', { replace: true });
    } catch (err) {
      if (axios.isAxiosError(err)) {
        switch (err.response?.status) {
          case 401:
            setError('Invalid email or password.');
            break;

          case 422:
            setError('Please check your email and password.');
            break;

          case 403:
          case 419:
            setError('Session initialization failed. Please try again.');
            break;

          case 429:
            setError('Too many attempts. Please try again later.');
            break;

          default:
            setError('Unable to sign in. Please try again.');
        }
      } else {
        setError('An unexpected error occurred.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="login-form">
      <div className="login-form-heading">
        <span className="login-eyebrow">SECURE WORKSPACE ACCESS</span>
        <h2>Welcome Back</h2>
        <p>Sign in to explore the IntelliOps platform.</p>
      </div>

      <form onSubmit={handleSubmit}>
        <div className="login-form-fields">
          <Input
            label="Email address"
            type="email"
            placeholder="name@company.com"
            autoComplete="email"
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
              setError('');
            }}
            disabled={isLoading}
            required
          />

          <div className="password-field">
            <Input
              label="Password"
              type="password"
              placeholder="Enter your password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
                setError('');
              }}
              disabled={isLoading}
              required
            />

            <Link to="/forgot-password" className="forgot-password forgot-password--inline">
              Forgot password?
            </Link>
          </div>

          {error && (
            <div className="login-form-error" role="alert">
              {error}
            </div>
          )}
        </div>

        <Button type="submit" fullWidth isLoading={isLoading}>
          SIGN IN →
        </Button>
      </form>

      <p className="login-help">
        Need help? <strong>Contact your administrator</strong>
      </p>
    </div>
  );
}

export default LoginForm;
