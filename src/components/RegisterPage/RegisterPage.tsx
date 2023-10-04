import { createGlobalStyle } from 'styled-components';
import Image from 'next/image';

import { Button } from '../Button/Button';

import Logo from '../../../public/logo.png';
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
  return (
    <S.SignInBackground>
      <GlobalStyle />
      <S.SignInContainer>
        <S.Logo>
          <Image src={Logo} alt="dronex logo" />
        </S.Logo>
        <S.SignUpForm>
          <S.ParagraphText>Create account</S.ParagraphText>
          <S.SignUpBody>
            <Button onClick={() => console.log('test')} text="Get started" />
            <S.NoAccount>
              <S.NoAccountText>Already have an account?</S.NoAccountText>
              <S.SignUpText>Log in</S.SignUpText>
            </S.NoAccount>
          </S.SignUpBody>
        </S.SignUpForm>
      </S.SignInContainer>
    </S.SignInBackground>
  );
};
