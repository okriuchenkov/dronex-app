import { ReactNode } from 'react';

import * as S from './Input.styled';

interface InputProps {
  value: string;
  onChange: (newVal: string) => void;
  placeholder: string;
  type: string;
  afterSlotIcon?: ReactNode;
}

export const Input = ({
  value,
  onChange,
  placeholder,
  type,
  afterSlotIcon,
}: InputProps) => {
  return (
    <S.Input
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      type={type}
    ></S.Input>
  );
};
