import Image from 'next/image';

import { Icon } from '../Icon/Icon';
import s from './BankCard.module.css';

interface BankCardProps {
  brand: 'visa' | 'mastercard';
  last4: string;
  holder: string;
  exp: string;
  tone?: 'accent' | 'surface';
}

export const BankCard = ({ brand, last4, holder, exp, tone = 'surface' }: BankCardProps) => (
  <div className={`${s.card} ${s[tone]}`} aria-label={`${brand} card ending ${last4}`} role="group">
    {brand === 'visa' ? (
      <Icon src="/visa_logo_icon.svg" size={54} label="Visa" />
    ) : (
      <Image src="/mastercard_logo.svg" width={40} height={24} alt="Mastercard" />
    )}
    <p className={s.number}>
      <span>****</span><span>****</span><span>****</span><span>{last4}</span>
    </p>
    <div className={s.foot}>
      <div><p className={s.label}>Name</p><p className={s.value}>{holder}</p></div>
      <div className={s.right}><p className={s.label}>MM/YY</p><p className={s.value}>{exp}</p></div>
    </div>
  </div>
);
