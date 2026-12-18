import { PromoPage } from '@/components/PromoPage/PromoPage';

export default async function Promo({ searchParams }: { searchParams: Promise<{ order?: string | string[] }> }) {
  const { order } = await searchParams;
  return <PromoPage orderId={typeof order === 'string' ? order : undefined} />;
}
