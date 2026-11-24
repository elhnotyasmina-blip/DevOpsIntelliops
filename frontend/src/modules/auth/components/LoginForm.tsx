
import { useNavigate } from 'react-router-dom';

import Input from '../../../components/ui/Input';
import Button from '../../../components/ui/Button';

function LoginForm() {
  const navigate = useNavigate();

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    // Redirection temporaire vers le Dashboard
    navigate('/dashboard');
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
            required
          />

          <div className="password-field">
            <Input
              label="Password"
              type="password"
              placeholder="Enter your password"
              autoComplete="current-password"
              required
            />
            <button
              type="button"
              className="forgot-password forgot-password--inline"
            >
              Forgot password?
            </button>
          </div>
        </div>

        <Button type="submit" fullWidth>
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
