import { redirect } from 'next/navigation';

// The shop step is gone: an order starts in the catalog (old links and bookmarks land there).
export default function Order() {
  redirect('/catalog');
}
