import { createGlobalStyle } from 'styled-components';
import { useEffect, useState } from 'react';

import { Header } from '../Header/Header';
import { Section } from './Section/Section';

import * as S from './HomePage.styled';
import { PaymentModal } from './PaymentModal/PaymentModal';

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
  const [orders, setOrders] = useState(items);
  const [isPaymentModalOpen, setIsPaymentModalOpen] = useState(false);

  useEffect(() => {
    if (searchValue.length === 0) {
      setOrders(items);
    } else {
      setOrders((prev) => {
        const filteredPayment = prev.payment.filter((item) =>
          item.trackingNumber.includes(searchValue)
        );
        const filteredCurrent = prev.current.filter((item) =>
          item.trackingNumber.includes(searchValue)
        );
        const filteredHistory = prev.history.filter((item) =>
          item.trackingNumber.includes(searchValue)
        );

        return {
          current: filteredCurrent,
          payment: filteredPayment,
          history: filteredHistory,
        };
      });
    }
  }, [searchValue]);

  return (
    <S.HomePageContainer>
      <GlobalStyle />
      <Header
        searchValue={searchValue}
        setSearchValue={setSearchValue}
        withSearch
      />
      <Section
        title="Expecting payment"
        items={orders.payment}
        setIsPaymentModalOpen={setIsPaymentModalOpen}
      />
      <Section title="Current activity" items={orders.current} />
      <Section title="Tracking history" items={orders.history} />
      <PaymentModal
        isPaymentModalOpen={isPaymentModalOpen}
        setIsPaymentModalOpen={setIsPaymentModalOpen}
      />
    </S.HomePageContainer>
  );
};
