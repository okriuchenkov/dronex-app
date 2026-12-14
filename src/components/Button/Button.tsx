import s from './Button.module.css';

interface ButtonProps {
  text: string;
  onClick: () => void;
  disabled?: boolean;
}

export const Button = ({ text, onClick, disabled }: ButtonProps) => {
  return (
    <button className={s.ButtonStyled} disabled={disabled} onClick={onClick}>
      {text}
    </button>
  );
};
