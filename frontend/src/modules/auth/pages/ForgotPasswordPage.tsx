import AuthLayout from '../../../layouts/AuthLayout';
import ForgotPasswordForm from '../components/ForgotPasswordForm';

function ForgotPasswordPage() {
  return (
    <AuthLayout variant="recovery">
      <ForgotPasswordForm />
    </AuthLayout>
  );
}

export default ForgotPasswordPage;
