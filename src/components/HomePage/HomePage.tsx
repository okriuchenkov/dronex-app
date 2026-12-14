'use client';

import { useState } from 'react';

import { AppHeader } from '../AppHeader/AppHeader';
import { TabBar } from '../TabBar/TabBar';
import { Section } from './Section/Section';

import s from './HomePage.module.css';
import { PaymentModal } from './PaymentModal/PaymentModal';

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
  const [isPaymentModalOpen, setIsPaymentModalOpen] = useState(false);

  const byNumber = (item: { trackingNumber: string }) =>
    item.trackingNumber.includes(searchValue.trim().toUpperCase());
  const orders = {
    payment: items.payment.filter(byNumber),
    current: items.current.filter(byNumber),
    history: items.history.filter(byNumber),
  };

  return (
    <div className={s.HomePageContainer}>
      <AppHeader search={{ value: searchValue, onChange: setSearchValue }} />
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
      <TabBar active="home" />
    </div>
  );
};
