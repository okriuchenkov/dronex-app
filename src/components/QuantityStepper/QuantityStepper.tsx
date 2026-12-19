import { Icon } from '../Icon/Icon';

import s from './QuantityStepper.module.css';

interface Props {
  value: number;
  min: number;
  max: number; // plus is inactive from here
  disabled?: boolean;
  onChange: (value: number) => void;
}

export const QuantityStepper = ({ value, min, max, disabled, onChange }: Props) => (
  <div className={s.stepper} role="group" aria-label="Quantity">
    <button type="button" className={s.button} aria-label="Fewer" disabled={disabled || value <= min} onClick={() => onChange(value - 1)}>
      <Icon src="/icons/minus.svg" size={20} />
    </button>
    <b className={s.value}>{value}</b>
    <button type="button" className={s.button} aria-label="More" disabled={disabled || value >= max} onClick={() => onChange(value + 1)}>
      <Icon src="/icons/plus.svg" size={20} />
    </button>
  </div>
);
