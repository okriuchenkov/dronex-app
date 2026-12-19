import Image from 'next/image';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';

import { decideAction, getCart, listMessages, useApi, type ActionOut, type Cart } from '@/api';

import { Icon } from '../Icon/Icon';
import { categoryIcon } from '../ParcelCard/ParcelCard';
import { WaitingLine } from '../WaitingLine/WaitingLine';

import s from './ActionCard.module.css';

const usd = (n: number) => `$${n.toFixed(2)}`;
const mins = (m: number) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`);
const clock = (ms: number) => `${Math.floor(ms / 60_000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}`;
const icon = (c: string) => categoryIcon[c as keyof typeof categoryIcon] ?? categoryIcon.food;

type Tone = 'ok' | 'bad' | 'mute';
const TONE_ICON = { ok: '/icons/check-circle.svg', bad: '/icons/alert.svg', mute: '/icons/dash-circle.svg' };

// What the footer says once the card is no longer waiting. Texts: docs/design/m6/notes.md.
function outcome(a: ActionOut): { tone: Tone; title: string; text: string } {
  const lines = a.lines;
  const ok = lines.filter((l) => l.ok);
  if (a.kind === 'add_to_cart') { // texts: docs/design/m6b/notes.md
    if (a.status === 'declined') return { tone: 'mute', title: 'Not added', text: 'You chose not to add it. Your cart is unchanged.' };
    if (a.status === 'expired') return { tone: 'mute', title: 'This card expired', text: 'Ask again and I will make a new one.' };
    if (a.status === 'failed') return { tone: 'bad', title: 'Something went wrong', text: a.message ?? 'Check your cart.' };
    if (!lines[0]?.ok) return { tone: 'bad', title: 'Couldn’t add it', text: lines[0]?.text ?? 'Check your cart.' };
    return { tone: 'ok', title: 'Added to the cart', text: `Added from ${a.card.shop}. Nothing is reserved until checkout.` };
  }
  if (a.status === 'declined') return { tone: 'mute', title: 'Kept as is', text: 'Nothing was changed.' };
  if (a.status === 'expired') return { tone: 'mute', title: 'This request has expired', text: 'Nothing was changed. Ask again if you still need it.' };
  if (a.status === 'failed') return { tone: 'bad', title: 'Something went wrong', text: a.message ?? 'Check your orders.' };
  if (a.kind === 'change_address') {
    return lines[0]?.ok ? { tone: 'ok', title: 'Address changed', text: lines[0].text } : { tone: 'bad', title: 'Address not changed', text: lines[0]?.text ?? 'Check your orders.' };
  }
  const refunded = ok.reduce((n, l) => n + (l.amount ?? 0), 0);
  const only = lines.length === 1;
  const money = refunded > 0 ? `${usd(refunded)} refunded.` : 'Your refund is being processed.';
  if (!ok.length) return { tone: 'bad', title: only ? 'Order not cancelled' : 'No orders cancelled', text: 'Nothing was refunded.' };
  if (ok.length < lines.length) {
    const left = a.card.orders.filter((o) => lines.some((l) => l.orderId === o.orderId && !l.ok)).map((o) => o.trackingNumber).join(', ');
    return { tone: 'bad', title: `${ok.length} of ${lines.length} orders cancelled`, text: `${left} ${lines.length - ok.length > 1 ? 'were' : 'was'} not cancelled.` };
  }
  return { tone: 'ok', title: only ? 'Order cancelled' : `${lines.length} orders cancelled`, text: only && !refunded ? lines[0].text : money };
}

const unitsOf = (c: Cart, shop: string) => (c.shop?.name === shop ? c.lines.reduce((n, l) => n + l.quantity, 0) || undefined : undefined);
const items = (n: number) => `${n} ${n === 1 ? 'item' : 'items'}`;
// The cart's count right now, only for a card confirmed on this screen (`confirmed`): the cart is read after the answer
// and again after every change (useApi), so it never states a number from before. Cards from history have no number.
const Held = ({ shop }: { shop: string }) => {
  const { data } = useApi(() => getCart(), []);
  const n = data && unitsOf(data, shop);
  return <>{n ? `Your cart has ${items(n)} from ${shop}.` : `Added from ${shop}.`} Nothing is reserved until checkout.</>;
};

// What a replace removes: the cart now, again after every change (useApi refetches on invalidate()), only while the card waits.
const Removes = ({ shop }: { shop: string }) => {
  const { data } = useApi(() => getCart(), []);
  const n = data && unitsOf(data, shop);
  return <span>{n ? `${items(n)} will be removed.` : 'Its items will be removed.'}</span>;
};

interface Props {
  action: ActionOut;
  expiresAt: number; // ms on this device's clock: Date.now() + the server's expiresInSeconds when the card arrived
  confirmed?: boolean; // Confirm was pressed on this screen (not a card from history): the done text may state the cart's count
  onChange: (a: ActionOut, confirmedHere?: boolean) => void; // a state that came from the server
  onExpire: () => void; // the countdown ended here: the card hides its buttons, nothing is fetched
}

// The confirmation card of the chat: the server's text, never the model's. Only the buttons confirm.
export const ActionCard = ({ action, expiresAt, confirmed, onChange, onExpire }: Props) => {
  const [busy, setBusy] = useState<'yes' | 'no'>();
  const [lost, setLost] = useState(false);
  const sent = useRef(false); // state is a render behind: two fast clicks would both get through
  const [now, setNow] = useState(() => Date.now());
  const waiting = action.status === 'pending';
  const left = expiresAt - now;

  // the answer may be lost (network) or the server still running: read the state again, never press for the user
  async function refresh(): Promise<ActionOut | undefined> {
    try {
      const a = (await listMessages()).find((m) => m.action?.id === action.id)?.action;
      if (a) onChange(a);
      return a ?? undefined;
    } catch { return undefined; }
  }

  async function press(confirm: boolean) {
    if (busy || sent.current) return;
    sent.current = true;
    setBusy(confirm ? 'yes' : 'no');
    setLost(false);
    try {
      onChange(await decideAction(action.id, confirm), confirm);
    } catch {
      const a = await refresh();
      if (!a || a.status === 'pending') setLost(true);
    }
    setBusy(undefined);
    sent.current = false;
  }

  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [waiting]);
  useEffect(() => { if (waiting && left <= 0 && !busy) onExpire(); }, [waiting, left, busy, onExpire]);
  useEffect(() => { // a stored card that was still running
    if (action.status !== 'running') return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [action.status, action.id]);

  const isCart = action.kind === 'add_to_cart';

  const isCancel = action.kind === 'cancel';
  const card = action.card;
  const orders = isCancel ? action.card.orders : [];
  const many = orders.length > 1;
  const verb = isCancel ? (many ? `Cancel ${orders.length} orders` : 'Cancel order') : isCart ? 'Add to cart' : 'Change address';
  const label = action.kind === 'cancel' ? (many ? card.title : `${card.title} ${orders[0].trackingNumber}`)
    : action.kind === 'add_to_cart' ? `${card.title}, ${action.card.product}` : `${card.title}, order ${action.card.trackingNumber}`;
  const out = !waiting && action.status !== 'running' ? outcome(action) : undefined;
  const past = !!out && out.tone !== 'ok' ? s.past : '';
  const lineOf = (id: string) => action.lines.find((l) => l.orderId === id);

  const order = (o: { orderId: string; trackingNumber: string; shop: string; category: string }, extra?: React.ReactNode) => (
    <div className={s.ord} key={o.orderId}>
      <span className={s.disc}><Image src={icon(o.category)} width={22} height={22} alt="" /></span>
      <span className={s.om}><small>{o.shop}</small><b>{o.trackingNumber}</b>{extra}</span>
    </div>
  );

  return (
    <section className={`${s.ac} ${past}`} aria-label={label}>
      <h3>{card.title}</h3>
      {action.kind === 'cancel' ? (
        <>
          <ul className={s.ords}>
            {action.card.orders.map((o) => {
              const l = lineOf(o.orderId);
              const row = l && many ? (
                l.ok ? <span className={s.rs}>Cancelled · {l.amount ? `${usd(l.amount)} refunded` : 'refund is being processed'}</span>
                  : <span className={`${s.rs} ${s.no}`}><Icon src="/icons/alert.svg" size={16} /><span>Not cancelled: {l.text}</span></span>
              ) : undefined;
              return (
                <li className={s.ordli} key={o.orderId}>
                  {order(o, row)}
                  {!out && <span className={s.amt}><small>Refund</small><b>{usd(o.refund)}</b></span>}
                </li>
              );
            })}
          </ul>
          {many && !out && <div className={s.sum}><span>Total refund</span><span>{usd(action.card.totalRefund)}</span></div>}
          {!out && <p className={`${s.hint} ${s.strong}`}>Full refund to the card you paid with.</p>}
        </>
      ) : action.kind === 'add_to_cart' ? (
        <>
          <div className={s.ord}>
            <span className={s.photo}><Image src={action.card.image} alt="" fill sizes="48px" /></span>
            <span className={s.om}><small>{action.card.shop}</small><b>{action.card.product}</b>{action.card.variant && <small>{action.card.variant}</small>}</span>
            <span className={s.amt}><small>{action.card.quantity} × {usd(action.card.price)}</small><b>{usd(action.card.total)}</b></span>
          </div>
          {!out && action.card.replacesCartFrom && (
            <div className={s.notice}>
              <Icon src="/icons/alert.svg" size={20} />
              <div><b>Replaces your cart from {action.card.replacesCartFrom}</b><Removes shop={action.card.replacesCartFrom} /></div>
            </div>
          )}
          {!out && <p className={s.hint}>{action.card.note}.</p>}
        </>
      ) : (
        <>
          {order(action.card)}
          <dl className={s.adr}><dt>From</dt><dd>{action.card.from}</dd><dt>To</dt><dd className={s.n}>{action.card.to}</dd></dl>
          <div className={s.cmp}>
            <div className={s.h}><span /><span>Now</span><span>New</span></div>
            <div className={s.r}><span>Flight time</span><span className={s.o}>{mins(action.card.now.flightMinutes)}</span><span className={s.n}>{mins(action.card.new.flightMinutes)}</span></div>
            <div className={s.r}><span>Total</span><span className={s.o}>{usd(action.card.now.total)}</span><span className={s.n}>{usd(action.card.new.total)}</span></div>
          </div>
          {!out && action.card.takeoffInMinutes > 0 && <WaitingLine minutes={action.card.takeoffInMinutes} inCard />}
        </>
      )}
      {out ? (
        <>
        <div className={`${s.res} ${s[out.tone]}`} role="status">
          <Icon src={TONE_ICON[out.tone]} size={22} />
          <div><b>{out.title}</b><small>{isCart && out.tone === 'ok' && confirmed ? <Held shop={action.card.shop} /> : out.text}</small></div>
        </div>
        {isCart && out.tone === 'ok' && <Link href="/cart" className={`${s.btn} ${s.ghost}`}>Open cart</Link>}
        </>
      ) : (
        <>
          {!isCart && <p className={s.hint}>Only a button confirms this. Writing “yes” in the chat does nothing.</p>}
          {lost && <p className={s.lost} role="alert">The answer didn’t come through. Check the card and try again.</p>}
          <div className={s.acts}>
            <button type="button" className={`${s.btn} ${s.primary}`} disabled={!!busy || !waiting} onClick={() => press(true)}>
              {busy === 'yes' && <span className={s.spinner} aria-hidden="true" />}
              {busy === 'yes' ? (isCancel ? 'Cancelling…' : isCart ? 'Adding…' : 'Changing…') : verb}
            </button>
            <button type="button" className={`${s.btn} ${s.ghost}`} disabled={!!busy || !waiting} onClick={() => press(false)}>{isCart ? 'Don’t add' : 'Keep as is'}</button>
          </div>
          {waiting && left <= 60_000 && (
            <p className={s.left} role="timer" aria-live="off"><Icon src="/icons/clock.svg" size={16} />Expires in {clock(Math.max(left, 0))}</p>
          )}
        </>
      )}
    </section>
  );
};
