import { createGlobalStyle } from 'styled-components';
import { useState } from 'react';

import { Header } from './Header/Header';

import * as S from './HomePage.styled';
import { Section } from './Section/Section';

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

const items = {
  payment: [
    {
      type: 'clothes',
      carrier: 'American Eagle',
      trackingNumber: 'FD554385773PW',
      date: '06/06/2023',
    },
  ],
  current: [
    {
      type: 'clothes',
      carrier: 'DXL',
      trackingNumber: 'FG345633445PN',
      time: '1:15 PM',
    },
    {
      type: 'food',
      carrier: 'Colson Patisserie',
      trackingNumber: 'GF838777484HH',
      time: '3:43 PM',
    },
  ],
  history: [
    {
      type: 'animals',
      carrier: 'Pet Supplies Plus',
      trackingNumber: 'GF838777484HH',
      date: '04/06/2023',
    },
    {
      type: 'medicine',
      carrier: 'Meds Pharmacy',
      trackingNumber: 'YY5433748333RF',
      date: '03/06/2023',
    },
    {
      type: 'electronics',
      carrier: 'Samsung Service Center',
      trackingNumber: 'RE6377436673PP',
      date: '02/06/2023',
    },
  ],
};

export const HomePage = () => {
  const [searchValue, setSearchValue] = useState('');

  return (
    <S.HomePageContainer>
      <GlobalStyle />
      <Header searchValue={searchValue} setSearchValue={setSearchValue} />
      <Section title="Expecting payment" items={items.payment} />
      <Section title="Current activity" items={items.current} />
      <Section title="Tracking history" items={items.history} />
    </S.HomePageContainer>
  );
};
