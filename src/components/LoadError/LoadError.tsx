import s from './LoadError.module.css';

// A failed load says so (a 401 leads to /sign anyway) instead of an empty screen.
export const LoadError = ({ what, message, onRetry }: { what?: 'profile' | 'cards' | 'orders'; message?: string; onRetry: () => void }) => (
  <div className={s.box}>
    <p role="alert" className={s.alert}>{message ?? `Couldn’t load your ${what}.`}</p>
    <button type="button" className={s.retry} onClick={onRetry}>Try again</button>
  </div>
);
