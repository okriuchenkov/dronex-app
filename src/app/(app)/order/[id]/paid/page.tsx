import { PaymentResultPage } from '@/components/PaymentResultPage/PaymentResultPage';

export default async function Paid({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PaymentResultPage orderId={id} />;
}
