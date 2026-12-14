import { AppHeader } from '../AppHeader/AppHeader';
import { Icon } from '../Icon/Icon';

import s from './SupportPage.module.css';

const questions = [
  'Where is my parcel right now?',
  'Why is my delivery delayed?',
  'How do I pay with a promo code?',
  'Can I change the delivery address?',
];

// Placeholder for the AI chat (M4): nothing here is interactive, nothing is sent.
export const SupportPage = () => (
  <div className={s.page}>
    <AppHeader title="Support" back="/home" />
    <main className={s.main}>
      <span className={s.logo}><Icon src="/support_icon.svg" size={40} /></span>
      <span className={s.badge}>COMING SOON</span>
      <h2 className={s.title}>AI assistant is coming soon</h2>
      <p className={s.text}>Soon you will be able to ask about your parcels, payments and delivery times right here.</p>
      <h3 className={s.sub}>You will be able to ask</h3>
      <ul className={s.list}>
        {questions.map((q) => (
          <li key={q} className={s.chip}>
            <Icon src="/support_icon.svg" size={18} />
            {q}
          </li>
        ))}
      </ul>
    </main>
    <div className={s.chat}>
      <input className={s.field} placeholder="Ask me anything…" aria-label="Message" disabled />
      <button type="button" className={s.send} aria-label="Send" disabled>
        <Icon src="/arrow_icon.svg" size={16} />
      </button>
    </div>
  </div>
);
