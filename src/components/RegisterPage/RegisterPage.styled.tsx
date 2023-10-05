import styled from '@emotion/styled';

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

export const AlternativeSignUp = styled.div`
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 60px;
`;

export const AlternativeSignUpTitle = styled.div`
  text-align: center;
  font-size: 14px;
  font-weight: 700;
  color: white;
`;

export const AlternativeSignUpOptions = styled.div`
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 10px;
  padding: 10px 32px;
`;

export const AlternativeSignUpOption = styled.div`
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 10px;
`;

export const AlternativeSignUpOptionText = styled.div`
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

export const LogInText = styled.div`
  padding-bottom: 4px;
  border-bottom-style: solid;
  border-bottom-width: 1px;
  width: fit-content;
  border-color: #ba1b1d;
  font-size: 16px;
  font-weight: 500;
  color: #ba1b1d;
`;
