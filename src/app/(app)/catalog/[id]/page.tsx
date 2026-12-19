import { ProductPage } from '@/components/ProductPage/ProductPage';

export default async function Product({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProductPage id={id} />;
}
