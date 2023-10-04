import { createGlobalStyle } from 'styled-components';
import Image from 'next/image';
import { useRouter } from 'next/router';

import { Button } from '../Button/Button';

import Logo from '../../../public/logo.png';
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
  const onSignUp = () => {
    router.push('/register');
  };

  return (
    <S.SignInBackground>
      <GlobalStyle />
      <S.SignInContainer>
        <S.Logo>
          <Image src={Logo} alt="dronex logo" />
        </S.Logo>
        <S.SignUpForm>
          <S.ParagraphText>
            Delivering your mail <br /> with the power <br />
            of flight
          </S.ParagraphText>
          <S.SignUpBody>
            <Button onClick={onSignUp} text="Get started" />
            <S.NoAccount>
              <S.NoAccountText>Have no account?</S.NoAccountText>
              <S.SignUpText>Sign up</S.SignUpText>
            </S.NoAccount>
          </S.SignUpBody>
        </S.SignUpForm>
      </S.SignInContainer>
    </S.SignInBackground>
  );
};
