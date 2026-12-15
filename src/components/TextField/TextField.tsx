import { useId, type ReactNode } from 'react';

import s from './TextField.module.css';

interface TextFieldProps {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
  type?: string;
  error?: string;
  hint?: string; // static helper text under the field, stays visible next to an error
  trailing?: ReactNode;
  inputMode?: 'text' | 'numeric' | 'email' | 'search' | 'tel';
  autoComplete?: string;
  name?: string;
  variant?: 'pill' | 'search'; // search: pill that stays visible on a surface-coloured page (history)
}

export const TextField = ({ value, onChange, placeholder, type = 'text', error, trailing, inputMode, autoComplete, name, variant, hint }: TextFieldProps) => {
  const errorId = useId();
  const hintId = useId();
  return (
    <div>
      <div className={`${s.field} ${error ? s.invalid : ''} ${variant ? `${s.pill} ${s[variant]}` : ''}`}>
        <input
          className={s.input}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          aria-label={placeholder}
          type={type}
          inputMode={inputMode}
          autoComplete={autoComplete}
          name={name}
          aria-invalid={error ? true : undefined}
          aria-describedby={[hint && hintId, error && errorId].filter(Boolean).join(' ') || undefined}
        />
        {trailing}
      </div>
      {hint && <p id={hintId} className={s.hint}>{hint}</p>}
      {error && <p id={errorId} className={s.error}>{error}</p>}
    </div>
  );
};
