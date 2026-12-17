import { AssistantPage } from '@/components/AssistantPage/AssistantPage';

export default async function Assistant({ searchParams }: { searchParams: Promise<{ q?: string }> }) {
  const { q } = await searchParams;
  return <AssistantPage initial={typeof q === 'string' ? q.slice(0, 500) : ''} />;
}
