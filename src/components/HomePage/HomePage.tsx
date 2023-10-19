import { createGlobalStyle } from 'styled-components';

import * as S from './HomePage.styled';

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

export const HomePage = () => {
  return (
    <S.HomePageContainer>
      <GlobalStyle />
      <S.Header>HEADER</S.Header>
    </S.HomePageContainer>
  );
};
