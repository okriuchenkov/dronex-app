import s from './EmptyState.module.css';

export const EmptyState = ({ title, text }: { title: string; text?: string }) => (
  <div className={s.empty}>
    <p className={s.title}>{title}</p>
    {text && <p className={s.text}>{text}</p>}
  </div>
);
