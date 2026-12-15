import s from './LoadError.module.css';

// A failed load says so (a 401 leads to /sign anyway) instead of an empty screen.
export const LoadError = ({ what, onRetry }: { what: 'profile' | 'cards'; onRetry: () => void }) => (
  <div className={s.box}>
    <p role="alert" className={s.alert}>Couldn’t load your {what}.</p>
    <button type="button" className={s.retry} onClick={onRetry}>Try again</button>
  </div>
);
