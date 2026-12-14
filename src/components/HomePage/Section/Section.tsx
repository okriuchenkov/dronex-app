import Image from 'next/image';
import { useRouter } from 'next/navigation';

import dollarIcon from '../../../../public/dollar_icon.svg';
import detailsIcon from '../../../../public/details_icon.svg';
import arrowIcon from '../../../../public/arrow_icon.svg';
import clothesIcon from '../../../../public/clothes_icon.svg';
import foodIcon from '../../../../public/food_icon.svg';
import animalsIcon from '../../../../public/animals_icon.svg';
import medicineIcon from '../../../../public/medicine_icon.svg';
import electronicsIcon from '../../../../public/electronic_icon.svg';

import s from './Section.module.css';

interface SectionItem {
  type: string;
  carrier: string;
  trackingNumber: string;
  date?: string;
  time?: string;
}

interface SectionProps {
  title: string;
  items: SectionItem[];
  setIsPaymentModalOpen?: (state: boolean) => void;
}

const getSectionTypeIcon = (title: string) => {
  if (title === 'Expecting payment') {
    return dollarIcon;
  } else if (title === 'Current activity') {
    return arrowIcon;
  } else {
    return detailsIcon;
  }
};

const getSectionItemIcon = (type: string) => {
  let icon;
  switch (type) {
    case 'clothes': {
      icon = clothesIcon;
      break;
    }
    case 'food': {
      icon = foodIcon;
      break;
    }
    case 'animals': {
      icon = animalsIcon;
      break;
    }
    case 'medicine': {
      icon = medicineIcon;
      break;
    }
    case 'electronics': {
      icon = electronicsIcon;
      break;
    }
    default: {
      icon = electronicsIcon;
      break;
    }
  }
  return icon;
};

export const Section = ({
  title,
  items,
  setIsPaymentModalOpen,
}: SectionProps) => {
  const router = useRouter();

  return (
    <div className={s.SectionWrapper}>
      <div className={s.SectionTitle}>{title}</div>
      <div className={s.SectionItems}>
        {items.map(({ type, carrier, trackingNumber, date, time }, index) => (
          <div className={s.SectionItem} key={index}>
            <div className={s.SectionItemBody}>
              <div className={s.SectionItemIcon}>
                <Image src={getSectionItemIcon(type)} alt="Section Item Icon" />
              </div>
              <div className={s.SectionItemInfo}>
                <div className={s.SectionItemCarrierName}>{carrier}</div>
                <div className={s.SectionItemCarrierDescription}>
                  <div className={s.SectionItemCarrierNumber}>
                    {trackingNumber}
                  </div>
                  {date ? (
                    <div className={s.SectionItemCarrierDate}>{date}</div>
                  ) : (
                    <div className={s.SectionItemCarrierTime}>{time}</div>
                  )}
                </div>
              </div>
            </div>
            <div
              className={`${s.SectionType} ${title === 'Expecting payment' ? s.Dollar : ''}`}
              onClick={() => {
                if (title === 'Expecting payment' && setIsPaymentModalOpen) {
                  setIsPaymentModalOpen(true);
                }

                if (title === 'Current activity') {
                  router.push('/track');
                }
              }}
            >
              <Image
                src={getSectionTypeIcon(title)}
                alt="Section Type Icon"
                width={24}
                height={24}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
