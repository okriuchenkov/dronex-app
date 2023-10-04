import * as S from './Button.styled';

interface ButtonProps {
  text: string;
  onClick: () => void;
}

export const Button = ({ text, onClick }: ButtonProps) => {
  return <S.ButtonStyled onClick={onClick}>{text}</S.ButtonStyled>;
};
