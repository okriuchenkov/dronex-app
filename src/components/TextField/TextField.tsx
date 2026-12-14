import { useId, type ReactNode } from 'react';

import s from './TextField.module.css';

interface TextFieldProps {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
  type?: string;
  error?: string;
  trailing?: ReactNode;
  inputMode?: 'text' | 'numeric' | 'email' | 'search' | 'tel';
  autoComplete?: string;
  name?: string;
  variant?: 'pill' | 'search'; // search: pill that stays visible on a surface-coloured page (history)
}

export const TextField = ({ value, onChange, placeholder, type = 'text', error, trailing, inputMode, autoComplete, name, variant }: TextFieldProps) => {
  const errorId = useId();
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
          aria-describedby={error ? errorId : undefined}
        />
        {trailing}
      </div>
      {error && <p id={errorId} className={s.error}>{error}</p>}
    </div>
  );
};
