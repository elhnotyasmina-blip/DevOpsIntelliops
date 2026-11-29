import AuthLayout from '../../../layouts/AuthLayout';
import ResetPasswordForm from '../components/ResetPasswordForm';

function ResetPasswordPage() {
  return (
    <AuthLayout variant="recovery">
      <ResetPasswordForm />
    </AuthLayout>
  );
}

export default ResetPasswordPage;
