import Image from 'next/image';

import visaLogo from '../../../../public/visa_logo_icon.svg';
import arrowLogo from '../../../../public/arrow_icon.svg';

import { Button } from '../../Button/Button';

import * as S from './PaymentModal.styled';

interface PaymentModalProps {
  isPaymentModalOpen: boolean;
  setIsPaymentModalOpen: (state: boolean) => void;
}

export const PaymentModal = ({
  isPaymentModalOpen,
  setIsPaymentModalOpen,
}: PaymentModalProps) => {
  return (
    isPaymentModalOpen && (
      <S.PaymentModalWrapper>
        <S.UpperDividerWrapper>
          <S.UpperDivider />
        </S.UpperDividerWrapper>
        <S.CreditCardWrapper>
          <S.PaymentTitle>Payment</S.PaymentTitle>
          <S.CreditCard>
            <S.CreditCardText>
              Credit card: 4465 **** **** 0055
            </S.CreditCardText>
            <S.CVVWrapper>
              <S.CVVText>Enter CVV</S.CVVText>
              <Image src={visaLogo} alt="Visa Logo" />
            </S.CVVWrapper>
          </S.CreditCard>
        </S.CreditCardWrapper>
        <S.PromocodeWrapper>
          <S.PromocodeText>Promocode</S.PromocodeText>
          <S.PromocodeLinkWrapper>
            <S.VerticalDivider />
            <Image src={arrowLogo} alt="Arrow Logo" width={24} height={24} />
          </S.PromocodeLinkWrapper>
        </S.PromocodeWrapper>
        <S.AmountWrapper>
          <S.AmountText>
            <span>Amount:</span>
            <span>$22</span>
          </S.AmountText>
          <S.AmountText>
            <span>Taxes:</span>
            <span>$2.84</span>
          </S.AmountText>
        </S.AmountWrapper>
        <Button
          text="Pay $24.84"
          onClick={() => setIsPaymentModalOpen(false)}
        />
      </S.PaymentModalWrapper>
    )
  );
};
