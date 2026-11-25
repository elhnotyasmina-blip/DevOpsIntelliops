import { Link } from 'react-router-dom';
import { ArrowLeft, Send } from 'lucide-react';

import Input from '../../../components/ui/Input';
import Button from '../../../components/ui/Button';

function ForgotPasswordForm() {
  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    // TODO: Integrate the forgot password API.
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
            required
          />
        </div>

        <Button type="submit" fullWidth>
          <span className="recovery-button-content">
            Send reset link
            <Send size={16} />
          </span>
        </Button>
      </form>

      <Link to="/login" className="recovery-back-link">
        <ArrowLeft size={14} />
        Back to login
      </Link>
    </div>
  );
}

export default ForgotPasswordForm;
