import styled from '@emotion/styled';

export const SignInContainer = styled.div`
  height: 100vh;
  width: 100vw;
  display: flex;
  flex-direction: column;
  align-items: center;
  background-color: #101010;
`;

export const SignInForm = styled.div`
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
  margin-bottom: 32px;
  font-weight: 700;
  text-align: left;
`;

export const Inputs = styled.div`
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
  margin-bottom: 24px;
`;

export const PasswordInput = styled.div`
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
`;

export const Policy = styled.div`
  display: flex;
  flex-direction: column;
  width: 100%;
  gap: 12px;
  margin-top: 24px;
  align-items: center;
  justify-content: center;
`;

export const AgreeText = styled.div`
  font-size: 16px;
  font-weight: 400;
  color: #8c8c8c;
`;

export const PolicyLink = styled.div`
  padding-bottom: 4px;
  border-bottom-style: solid;
  border-bottom-width: 1px;
  width: fit-content;
  border-color: #ba1b1d;
  font-size: 16px;
  font-weight: 500;
  color: #ba1b1d;
`;

export const AlternativeSignIn = styled.div`
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 60px;
`;

export const AlternativeSignInTitle = styled.div`
  text-align: center;
  font-size: 14px;
  font-weight: 700;
  color: white;
`;

export const AlternativeSignInOptions = styled.div`
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 10px;
  padding: 10px 32px;
`;

export const AlternativeSignInOption = styled.div`
  display: flex;
  width: 180px;
  justify-content: center;
  align-items: center;
  gap: 10px;
`;

export const AlternativeSignInOptionText = styled.div`
  font-size: 18px;
  font-weight: 500;
  color: #fff;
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

export const ForgotPasswordText = styled.div`
  font-size: 12px;
  font-weight: 400;
  color: #8c8c8c;
  display: flex;
  justify-content: flex-end;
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
