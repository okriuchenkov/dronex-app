'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Fragment, useEffect, useRef, useState } from 'react';

import { ApiError, chat, clearChat, listMessages, useApi, type ActionOut, type AssistantMessage } from '@/api';

import { ActionCard } from '../ActionCard/ActionCard';
import { Button } from '../Button/Button';
import { ConfirmDialog } from '../ConfirmDialog/ConfirmDialog';
import { Icon } from '../Icon/Icon';
import { LoadError } from '../LoadError/LoadError';

import s from './AssistantPage.module.css';

const SUGGESTIONS = ['Where is my parcel?', 'Why is it late?', 'Can I still cancel?', 'What did I pay?'];
const LIMITS = ['assistant_user_limit', 'assistant_ip_limit', 'assistant_service_limit', 'assistant_resting'];

type Item = Omit<AssistantMessage, 'id' | 'createdAt'> & { id: string; pending?: boolean; expiresAt?: number }; // expiresAt: this device's clock + the card's expiresInSeconds
interface Problem { code: string; message: string; question?: string; cut?: boolean } // cut: a partial answer is on screen

const deadline = (a: ActionOut | null) => (a ? Date.now() + a.expiresInSeconds * 1000 : undefined);

const Avatar = ({ big }: { big?: boolean }) => (
  <span className={`${s.av} ${big ? s.big : ''}`} data-theme="dark"><Icon src="/icons/drone.svg" size={big ? 36 : 20} /></span>
);

export const AssistantPage = ({ initial }: { initial: string }) => {
  const router = useRouter();
  const { data: stored, error, reload } = useApi(() => listMessages(), []);
  const [items, setItems] = useState<Item[]>([]);
  const [text, setText] = useState(initial);
  const [status, setStatus] = useState(''); // the tool line of the running turn
  const [running, setRunning] = useState(false);
  const [problem, setProblem] = useState<Problem>();
  const [confirmed, setConfirmed] = useState<string[]>([]); // cards whose Confirm was pressed on this screen (their ids survive the re-read of the chat)
  const [announce, setAnnounce] = useState(''); // a polite live region: a card that appears is read out, focus stays in the input
  const [asking, setAsking] = useState(false);
  const [clearing, setClearing] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const loaded = useRef(false);
  const abort = useRef<AbortController>(undefined);
  const busy = useRef(false); // state is a render behind: a double tap would start two turns

  useEffect(() => {
    if (stored && !loaded.current) {
      loaded.current = true;
      setItems(stored.map((m) => ({ ...m, expiresAt: deadline(m.action) })));
    }
  }, [stored]);
  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight }); }, [items, status, problem]);
  // after a turn: the input is enabled only once this render commits, so focus here (not in send())
  const ran = useRef(false);
  useEffect(() => {
    if (running) ran.current = true;
    else if (ran.current) input.current?.focus();
  }, [running]);
  useEffect(() => { if (stored && initial) input.current?.focus(); }, [stored, initial]);

  const limited = LIMITS.includes(problem?.code ?? '');
  const notice = limited || !problem?.cut && ['assistant_rate_limited', 'assistant_overloaded'].includes(problem?.code ?? ''); // per minute / busy: the notice, the input stays
  const patch = (fn: (m: Item) => Item) => setItems((all) => all.map((m, i) => (i === all.length - 1 ? fn(m) : m)));

  async function send(question: string, retry = false) {
    question = question.trim();
    if (!question || busy.current) return;
    busy.current = true;
    setText('');
    setProblem(undefined);
    setStatus('');
    setRunning(true);
    const id = crypto.randomUUID();
    // a retry drops the old question and whatever answered it (nothing, or a partial answer)
    setItems((all) => [...(retry ? all.slice(0, all.findLastIndex((m) => m.role === 'user')) : all), { id, role: 'user', text: question, button: null, sources: [], action: null }, { id: `${id}a`, role: 'assistant', text: '', button: null, sources: [], action: null, pending: true }]);
    abort.current = new AbortController();
    let streamed = false;
    await chat(question, (e) => {
      if (e.type === 'status') setStatus(e.text);
      else if (e.type === 'delta') {
        streamed = true;
        patch((m) => ({ ...m, text: m.text + e.text }));
      }
      else if (e.type === 'button') patch((m) => ({ ...m, button: { kind: e.kind, orderId: e.orderId } }));
      else if (e.type === 'sources') patch((m) => ({ ...m, sources: e.sources }));
      else if (e.type === 'confirm') {
        const action: ActionOut = e; // the event is the action plus its type tag
        patch((m) => ({ ...m, action, expiresAt: deadline(action) }));
        setAnnounce(''); // clear first: a second card with the same title is read out again
        setTimeout(() => setAnnounce(`${action.card.title}${action.kind === 'change_address' ? `, order ${action.card.trackingNumber}` : action.kind === 'add_to_cart' ? `, ${action.card.product}` : ''}`), 50);
      }
      else if (e.type === 'done') patch((m) => ({ ...m, text: e.text, pending: false })); // the stored answer, not the streamed one
      else if (e.type === 'error') {
        // nothing shown: the question was not saved, the bubble goes; a partly shown answer stays
        setItems((all) => (streamed ? all.map((m) => ({ ...m, pending: false })) : all.slice(0, -1)));
        setProblem({ code: e.code, message: e.message, question, cut: streamed });
      }
    }, abort.current.signal);
    setStatus('');
    busy.current = false;
    setRunning(false);
  }

  // a decided card: the server added its result message to the chat, so read the conversation again (not mid-turn: the live bubble has no stored id)
  const setAction = (id: string, action: ActionOut, confirmedHere?: boolean) => {
    if (confirmedHere) setConfirmed((c) => [...c, action.id]);
    setItems((all) => all.map((m) => (m.id === id ? { ...m, action, expiresAt: deadline(action) } : m)));
    if (action.status === 'pending' || action.status === 'running' || busy.current) return;
    listMessages().then((all) => { if (!busy.current) setItems(all.map((m) => ({ ...m, expiresAt: deadline(m.action) }))); }, () => {});
  };

  // the countdown ended on this device: no buttons, and no request (the server decides on a press)
  const expire = (id: string) => setItems((all) => all.map((m) => (m.id === id && m.action ? { ...m, action: { ...m.action, status: 'expired' } } : m)));

  async function clear() {
    setClearing(true);
    try {
      await clearChat();
      setItems([]);
      setProblem(undefined);
      setAsking(false);
    } catch { /* the dialog stays: try again */ }
    setClearing(false);
  }

  const code = error instanceof ApiError ? error.code : undefined;
  const header = (
    <div className={s.top}>
      <Link href="/home" className={s.round} aria-label="Back"><Icon src="/arrow_back.svg" size={14} /></Link>
      <h1 className={s.title}>Assistant</h1>
      {stored && items.length > 0 ? <button type="button" className={s.clear} onClick={() => setAsking(true)}>Clear chat</button> : <span className={s.sp} />}
    </div>
  );

  if (code === 'assistant_demo_only') {
    return (
      <div className={s.page}>
        {header}
        <div className={s.center}>
          <span className={s.bigIc}><Icon src="/icons/lock.svg" size={32} /></span>
          <h2 className={s.h2}>The assistant is available in the demo</h2>
          <p className={s.p}>Tap &quot;Try demo&quot; on the sign-in screen to chat about sample orders.</p>
        </div>
        <Button onClick={() => router.push('/home')}>Back to home</Button>
      </div>
    );
  }

  const placeholder = limited ? (problem?.code === 'assistant_user_limit' || problem?.code === 'assistant_ip_limit' ? problem.message : 'Back tomorrow')
    : running ? 'Waiting for the answer…' : 'Ask about your parcels';

  return (
    <div className={s.page}>
      {header}
      <div className={s.msgs} ref={scroller}>
        {!stored && (error ? (code === 'assistant_unavailable' ? <p className={s.p} role="alert">{error.message}</p> : <LoadError message="Couldn’t load the conversation." onRetry={reload} />)
          : <div className={s.ld}><span className={`${s.spinner} ${s.bigSpinner}`} role="status" aria-label="Loading" /></div>)}
        {stored && items.length === 0 && !running && (
          <>
            <div className={s.hello}>
              <Avatar big />
              <h2 className={s.h2}>How can I help?</h2>
              <p className={s.p}>Ask about your orders, delays and payments.</p>
            </div>
            <ul className={s.sg}>
              {SUGGESTIONS.map((q) => (
                <li key={q}>
                  <button type="button" className={s.chipq} disabled={limited} onClick={() => send(q)}>{q}<Icon src="/icons/chevron-right.svg" size={20} /></button>
                </li>
              ))}
            </ul>
          </>
        )}
        {items.map((m) => (
          <Fragment key={m.id}>
          <div className={`${s.msg} ${m.role === 'user' ? s.u : ''}`}>
            {m.role === 'assistant' && <Avatar />}
            {m.pending && !m.text ? (
              <div className={s.stat} role="status"><span className={s.spinner} aria-hidden="true" />{status || 'Thinking…'}</div>
            ) : (
              <div className={s.col}>
                <div className={s.bub}>
                  {m.text}{m.pending && <span className={s.caret} aria-hidden="true" />}
                  {m.sources.length > 0 && <p className={s.src}>From the rules: {m.sources.join(', ')}</p>}
                  {m.button && m.button.kind !== 'cart' && (
                    <Link href={`/track/${m.button.orderId}`} className={s.abtn}>{{ live_map: 'Open live map', order: 'Open order' }[m.button.kind]}</Link>
                  )}
                </div>
                {m.button?.kind === 'cart' && <Link href="/cart" className={s.open}><Icon src="/icons/cart.svg" size={20} />Open cart</Link>}
              </div>
            )}
          </div>
          {m.action && <ActionCard action={m.action} confirmed={confirmed.includes(m.action.id)} expiresAt={m.expiresAt ?? 0} onChange={(a, here) => setAction(m.id, a, here)} onExpire={() => expire(m.id)} />}
          </Fragment>
        ))}
        {problem && (notice ? (
          <div className={s.notice} role="status">
            <span className={s.ni}><Icon src="/icons/alert.svg" size={22} /></span>
            <div><b>{problem.message}</b>{(problem.code === 'assistant_user_limit' || problem.code === 'assistant_ip_limit') && <small>Your daily limit resets tomorrow.</small>}</div>
          </div>
        ) : (
          <>
            <div className={s.msg}>
              <Avatar />
              <div className={`${s.bub} ${s.err}`} role="alert">
                <span className={s.ni}><Icon src="/icons/alert.svg" size={22} /></span>
                <div><b>{problem.code === 'assistant_busy' ? 'Please wait' : 'Something went wrong'}</b><small>{problem.cut ? 'The answer was cut off.' : problem.code === 'assistant_busy' ? problem.message : `${problem.code === 'assistant_timeout' ? 'The answer took too long.' : problem.code === 'assistant_steps' ? 'Too many steps for one question. Try asking it more simply.' : 'The answer didn’t come through.'} Your question was not saved.`}</small></div>
              </div>
            </div>
            {problem.question && <button type="button" className={s.retry} onClick={() => send(problem.question!, true)}>Try again</button>}
          </>
        ))}
      </div>
      <p className={s.sr} role="status">{announce && `${announce}: press the button on the card to confirm.`}</p>
      {stored && (
        <form className={s.inw} onSubmit={(e) => { e.preventDefault(); send(text); }}>
          <div className={s.inp}>
            <input
              ref={input}
              className={s.field}
              aria-label="Message"
              placeholder={placeholder}
              maxLength={500}
              value={text}
              disabled={running || limited}
              onChange={(e) => setText(e.target.value)}
            />
            <button type="submit" className={`${s.send} ${text.trim() && !running && !limited ? s.on : ''}`} aria-label="Send" disabled={!text.trim() || running || limited}>
              <Icon src="/icons/send.svg" size={24} />
            </button>
          </div>
          <p className={s.fine}>Answers by Google Gemini. Demo data only.</p>
        </form>
      )}
      <ConfirmDialog open={asking} title="Clear this chat?" text="All messages will be deleted." confirm="Clear chat" keep="Keep chat" busy={clearing} onConfirm={clear} onClose={() => setAsking(false)} />
    </div>
  );
};
