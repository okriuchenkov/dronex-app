import s from './OrderDeliveryPage.module.css';

// Error block with a left stripe and "Try again".
export const Problem = ({ title, onRetry }: { title: string; onRetry: () => void }) => (
  <div>
    <div className={s.problem} role="alert">
      <p className={s.problemTitle}>{title}</p>
      <p className={s.muted}>Check your connection and try again.</p>
    </div>
    <button type="button" className={s.retry} onClick={onRetry}>Try again</button>
  </div>
);
