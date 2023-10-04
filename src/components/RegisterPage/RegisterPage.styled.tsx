import styled from '@emotion/styled';
import backgroundImage from '../../../public/signIn_background.png';

export const SignInBackground = styled.div`
  height: 100vh;
  width: 100vw;
  display: flex;
  background-image: url(${backgroundImage.src});
  background-size: cover;
`;

export const SignInContainer = styled.div`
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: center;
  padding: 80px 12px;
  width: 100%;
`;

export const Logo = styled.div`
  width: 100%;
  display: flex;
  justify-content: center;
  align-items: center;
`;

export const SignUpForm = styled.div`
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 32px;
  width: 100%;
`;

export const ParagraphText = styled.div`
  color: #fff;
  font-size: 32px;
  font-weight: 700;
  text-align: center;
`;

export const SignUpBody = styled.div`
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
`;

export const NoAccount = styled.div`
  display: flex;
  width: 100%;
  gap: 12px;
  align-items: flex-start;
  justify-content: center;
`;

export const NoAccountText = styled.div`
  font-size: 16px;
  font-weight: 400;
  color: #8c8c8c;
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
