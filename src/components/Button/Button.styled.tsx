import styled from '@emotion/styled';

export const ButtonStyled = styled.button<{ disabled?: boolean }>`
  width: 100%;
  height: 54px;
  display: flex;
  justify-content: center;
  align-items: center;
  color: #fff;
  background-color: ${({ disabled }) => (disabled ? '#7d1213' : '#ba1b1d')};
  border: none;
  border-radius: 6px;
  font-size: 18px;
  font-weight: 700;
`;
