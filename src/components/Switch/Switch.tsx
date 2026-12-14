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
    <span className={s.track} aria-hidden="true" />
  </label>
);
