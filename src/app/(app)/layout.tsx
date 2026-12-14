import { RequireSession } from '@/components/RequireSession/RequireSession';

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <RequireSession>{children}</RequireSession>;
}
