import s from './Input.module.css';

interface InputProps {
  value: string;
  onChange: (newVal: string) => void;
  placeholder: string;
  type: string;
}

export const Input = ({
  value,
  onChange,
  placeholder,
  type,
}: InputProps) => {
  return (
    <input className={s.Input}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      type={type}
    ></input>
  );
};
