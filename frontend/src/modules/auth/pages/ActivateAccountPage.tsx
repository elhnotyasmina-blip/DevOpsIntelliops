import AuthLayout from '../../../layouts/AuthLayout';
import ActivateAccountForm from '../components/ActivateAccountForm';

function ActivateAccountPage() {
  return (
    <AuthLayout variant="recovery">
      <ActivateAccountForm />
    </AuthLayout>
  );
}

export default ActivateAccountPage;
