import styled from '@emotion/styled';
import { Input } from '../Input/Input';

export const RegisterContainer = styled.div`
  height: 100vh;
  width: 100vw;
  display: flex;
  flex-direction: column;
  align-items: center;
  background-color: #101010;
`;

export const RegisterForm = styled.div`
  display: flex;
  flex-direction: column;
  margin-top: 100px;
  width: calc(100% - 24px);
  height: 100%;
  padding: 0 12px;
`;

export const ParagraphText = styled.div`
  color: #fff;
  font-size: 32px;
  margin-bottom: 16px;
  font-weight: 700;
  text-align: left;
`;

export const Account = styled.div`
  display: flex;
  width: 100%;
  gap: 12px;
  align-items: flex-start;
  justify-content: center;
  margin-top: 60px;
`;

export const AccountText = styled.div`
  font-size: 16px;
  font-weight: 400;
  color: #8c8c8c;
`;

export const InfoText = styled.div`
  font-size: 12px;
  font-weight: 400;
  color: #8c8c8c;
  display: flex;
  justify-content: flex-end;
  margin-bottom: 32px;
`;

export const SignUpText = styled.div`
  padding-bottom: 4px;
  border-bottom-style: solid;
  border-bottom-width: 1px;
  width: fit-content;
  border-color: #ba1b1d;
  font-size: 16px;
  font-weight: 500;
  color: #ba1b1d;
`;

export const Actions = styled.div`
  display: flex;
  flex-direction: column;
  gap: 24px;
  width: 100%;
`;
