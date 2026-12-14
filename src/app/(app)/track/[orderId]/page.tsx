import { LiveTrackingPage } from '@/components/LiveTrackingPage/LiveTrackingPage';

export default async function Track({ params }: { params: Promise<{ orderId: string }> }) {
  const { orderId } = await params;
  return <LiveTrackingPage orderId={orderId} />;
}
