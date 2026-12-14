import Image from 'next/image';

import visaLogo from '../../../../public/visa_logo_icon.svg';
import arrowLogo from '../../../../public/arrow_icon.svg';

import { Button } from '../../Button/Button';

import s from './PaymentModal.module.css';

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
      <div className={s.PaymentModalWrapper}>
        <div className={s.UpperDividerWrapper}>
          <div className={s.UpperDivider} />
        </div>
        <div className={s.CreditCardWrapper}>
          <div className={s.PaymentTitle}>Payment</div>
          <div className={s.CreditCard}>
            <div className={s.CreditCardText}>
              Credit card: 4465 **** **** 0055
            </div>
            <div className={s.CVVWrapper}>
              <div className={s.CVVText}>Enter CVV</div>
              <Image src={visaLogo} alt="Visa Logo" />
            </div>
          </div>
        </div>
        <div className={s.PromocodeWrapper}>
          <div className={s.PromocodeText}>Promocode</div>
          <div className={s.PromocodeLinkWrapper}>
            <div className={s.VerticalDivider} />
            <Image src={arrowLogo} alt="Arrow Logo" width={24} height={24} />
          </div>
        </div>
        <div className={s.AmountWrapper}>
          <div className={s.AmountText}>
            <span>Amount:</span>
            <span>$22</span>
          </div>
          <div className={s.AmountText}>
            <span>Taxes:</span>
            <span>$2.84</span>
          </div>
        </div>
        <Button
          text="Pay $24.84"
          onClick={() => setIsPaymentModalOpen(false)}
        />
      </div>
    )
  );
};
