import { createGlobalStyle } from 'styled-components';
import { useState } from 'react';
import Image from 'next/image';
import { useRouter } from 'next/router';

import { Button } from '../Button/Button';
import { Input } from '../Input/Input';

import facebookSrc from '../../../public/facebook.svg';
import googleSrc from '../../../public/google.svg';
import * as S from './RegisterPage.styled';

const GlobalStyle = createGlobalStyle`
  @font-face {
    font-family: 'Kallisto';
    src: url('../../../public/fonts/kallisto.otf') format('otf');
  }

  body {
    margin: 0;
    font-family: 'Kallisto', sans-serif;
  }
`;

export const RegisterPage = () => {
  const router = useRouter();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const onLogIn = () => {
    router.push('/sign');
  };

  const onRegister = () => {
    router.push('/home');
  };

  return (
    <S.RegisterContainer>
      <GlobalStyle />
      <S.RegisterForm>
        <S.ParagraphText>Create account</S.ParagraphText>
        <S.Inputs>
          <Input
            value={name}
            onChange={setName}
            type="text"
            placeholder="Name"
          />
          <Input
            value={email}
            onChange={setEmail}
            type="email"
            placeholder="E-mail"
          />
          <Input
            value={password}
            onChange={setPassword}
            type="password"
            placeholder="Password"
          />
        </S.Inputs>
        <Button
          disabled={
            name.length === 0 || email.length === 0 || password.length === 0
          }
          onClick={onRegister}
          text="Next"
        />
        <S.Policy>
          <S.AgreeText>By continuing, I agree to</S.AgreeText>
          <S.PolicyLink>Privacy Policy and Terms of Use</S.PolicyLink>
        </S.Policy>
        <S.AlternativeSignUp>
          <S.AlternativeSignUpTitle>Or Sign Up using</S.AlternativeSignUpTitle>
          <S.AlternativeSignUpOptions>
            <S.AlternativeSignUpOption>
              <Image src={facebookSrc} alt="facebook logo" />
              <S.AlternativeSignUpOptionText>
                Facebook
              </S.AlternativeSignUpOptionText>
            </S.AlternativeSignUpOption>
            <S.AlternativeSignUpOption>
              <Image src={googleSrc} alt="google logo" />
              <S.AlternativeSignUpOptionText>
                Google
              </S.AlternativeSignUpOptionText>
            </S.AlternativeSignUpOption>
          </S.AlternativeSignUpOptions>
        </S.AlternativeSignUp>
        <S.Account>
          <S.AccountText>Already have an account</S.AccountText>
          <S.LogInText onClick={onLogIn}>Log in</S.LogInText>
        </S.Account>
      </S.RegisterForm>
    </S.RegisterContainer>
  );
};
