import { useState } from 'react';

import { anotherBuyer, getMe, useApi } from '@/api';

import s from './AnotherBuyer.module.css';

// Demo accounts only: another buyer takes the last packs of the cart's first line, so the next checkout is refused.
// `line` names that line when the screen knows it (the cart); `refused`: what the demo makes fail, "checkout" or "Confirm".
export const AnotherBuyer = ({ line, refused }: { line?: string; refused: string }) => {
  const me = useApi(getMe, []);
  const [done, setDone] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!me.data?.isDemo) return null;
  const what = line ? `“${line}”` : 'the first line';

  async function press() {
    setBusy(true);
    setFailed(false);
    try {
      await anotherBuyer();
      setDone(what);
    } catch {
      setFailed(true);
    }
    setBusy(false);
  }

  return (
    <div className={s.demo}>
      <span className={s.tag}>Demo</span>
      <span className={s.text}>Demo accounts only. Takes the last packs of the first line{line ? ` (${what})` : ''}, so {refused} is refused.</span>
      {done && <p role="status" className={s.done}>Done. Another buyer took the last packs of {done}.</p>}
      {failed && <p role="alert" className={s.error}>Couldn’t simulate it. Try again.</p>}
      <button type="button" className={s.sim} onClick={press} disabled={busy}>Simulate: another buyer takes the last ones</button>
    </div>
  );
};
