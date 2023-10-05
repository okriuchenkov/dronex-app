'use client';

import { createGlobalStyle } from 'styled-components';
import Image from 'next/image';
import { useRouter } from 'next/navigation';

import { Button } from '../components/Button/Button';

import Logo from '../../public/logo.png';
import * as S from './page.styled';

const GlobalStyle = createGlobalStyle`
  @font-face {
    font-family: 'Kallisto';
    src: url('../../public/fonts/kallisto.otf') format('otf');
  }

  body {
    margin: 0;
    font-family: 'Kallisto', sans-serif;
  }
`;

const Home = () => {
  const router = useRouter();
  const onSignUp = () => {
    router.push('/register');
  };

  return (
    <S.HomeBackground>
      <GlobalStyle />
      <S.HomeContainer>
        <S.Logo>
          <Image src={Logo} alt="dronex logo" />
        </S.Logo>
        <S.HomeForm>
          <S.ParagraphText>
            Delivering your mail <br /> with the power <br />
            of flight
          </S.ParagraphText>
          <S.HomeBody>
            <Button onClick={onSignUp} text="Get started" />
            <S.NoAccount>
              <S.NoAccountText>Have no account?</S.NoAccountText>
              <S.HomeText onClick={onSignUp}>Sign up</S.HomeText>
            </S.NoAccount>
          </S.HomeBody>
        </S.HomeForm>
      </S.HomeContainer>
    </S.HomeBackground>
  );
};

export default Home;
