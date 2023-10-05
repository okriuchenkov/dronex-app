import { createGlobalStyle } from 'styled-components';
import { useState } from 'react';
import Image from 'next/image';
import { useRouter } from 'next/router';

import { Button } from '../Button/Button';
import { Input } from '../Input/Input';

import facebookSrc from '../../../public/facebook.svg';
import googleSrc from '../../../public/google.svg';
import * as S from './SignInPage.styled';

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

export const SignInPage = () => {
  const router = useRouter();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const onSignUp = () => {
    router.push('/register');
  };

  return (
    <S.SignInContainer>
      <GlobalStyle />
      <S.SignInForm>
        <S.ParagraphText>Sign In</S.ParagraphText>
        <S.Inputs>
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
        <Button onClick={() => console.log('test')} text="Next" />
        <S.Policy>
          <S.AgreeText>By continuing, I agree to</S.AgreeText>
          <S.PolicyLink>Privacy Policy and Terms of Use</S.PolicyLink>
        </S.Policy>
        <S.AlternativeSignIn>
          <S.AlternativeSignInTitle>Or Sign Up using</S.AlternativeSignInTitle>
          <S.AlternativeSignInOptions>
            <S.AlternativeSignInOption>
              <Image src={facebookSrc} alt="facebook logo" />
              <S.AlternativeSignInOptionText>
                Facebook
              </S.AlternativeSignInOptionText>
            </S.AlternativeSignInOption>
            <S.AlternativeSignInOption>
              <Image src={googleSrc} alt="google logo" />
              <S.AlternativeSignInOptionText>
                Google
              </S.AlternativeSignInOptionText>
            </S.AlternativeSignInOption>
          </S.AlternativeSignInOptions>
        </S.AlternativeSignIn>
        <S.Account>
          <S.AccountText>Have no account?</S.AccountText>
          <S.SignUpText onClick={onSignUp}>Sign up</S.SignUpText>
        </S.Account>
      </S.SignInForm>
    </S.SignInContainer>
  );
};
