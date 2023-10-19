import * as S from './Button.styled';

interface ButtonProps {
  text: string;
  onClick: () => void;
  disabled?: boolean;
}

export const Button = ({ text, onClick, disabled }: ButtonProps) => {
  return (
    <S.ButtonStyled disabled={disabled} onClick={onClick}>
      {text}
    </S.ButtonStyled>
  );
};
