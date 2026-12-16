import { DeliveredToast } from '@/components/DeliveredToast/DeliveredToast';
import { RequireSession } from '@/components/RequireSession/RequireSession';

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireSession>
      {children}
      <DeliveredToast />
    </RequireSession>
  );
}
