import { RequireSession } from '@/components/RequireSession/RequireSession';
import { SignInPage } from '@/components/SignInPage/SignInPage';

export default function Sign() {
  return (
    <RequireSession guest>
      <SignInPage />
    </RequireSession>
  );
}
