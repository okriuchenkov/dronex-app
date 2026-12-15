import s from './Switch.module.css';

interface SwitchProps {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
}

export const Switch = ({ checked, onChange, label }: SwitchProps) => (
  <label className={s.row}>
    <span>{label}</span>
    <input className={s.input} type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} />
    {/* Owner's call: the track looks the same in both themes (dark when off), so it takes the dark tokens. */}
    <span className={s.track} data-theme="dark" aria-hidden="true" />
  </label>
);
