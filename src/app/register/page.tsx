import { RequireSession } from '@/components/RequireSession/RequireSession';
import { RegisterPage } from '@/components/RegisterPage/RegisterPage';

export default function Register() {
  return (
    <RequireSession guest>
      <RegisterPage />
    </RequireSession>
  );
}
