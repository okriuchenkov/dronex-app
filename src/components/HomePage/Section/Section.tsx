import Image from 'next/image';
import { useRouter } from 'next/router';

import dollarIcon from '../../../../public/dollar_icon.svg';
import detailsIcon from '../../../../public/details_icon.svg';
import arrowIcon from '../../../../public/arrow_icon.svg';
import clothesIcon from '../../../../public/clothes_icon.svg';
import foodIcon from '../../../../public/food_icon.svg';
import animalsIcon from '../../../../public/animals_icon.svg';
import medicineIcon from '../../../../public/medicine_icon.svg';
import electronicsIcon from '../../../../public/electronic_icon.svg';

import * as S from './Section.styled';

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
    <S.SectionWrapper>
      <S.SectionTitle>{title}</S.SectionTitle>
      <S.SectionItems>
        {items.map(({ type, carrier, trackingNumber, date, time }, index) => (
          <S.SectionItem key={index}>
            <S.SectionItemBody>
              <S.SectionItemIcon>
                <Image src={getSectionItemIcon(type)} alt="Section Item Icon" />
              </S.SectionItemIcon>
              <S.SectionItemInfo>
                <S.SectionItemCarrierName>{carrier}</S.SectionItemCarrierName>
                <S.SectionItemCarrierDescription>
                  <S.SectionItemCarrierNumber>
                    {trackingNumber}
                  </S.SectionItemCarrierNumber>
                  {date ? (
                    <S.SectionItemCarrierDate>{date}</S.SectionItemCarrierDate>
                  ) : (
                    <S.SectionItemCarrierTime>{time}</S.SectionItemCarrierTime>
                  )}
                </S.SectionItemCarrierDescription>
              </S.SectionItemInfo>
            </S.SectionItemBody>
            <S.SectionType
              onClick={() => {
                if (title === 'Expecting payment' && setIsPaymentModalOpen) {
                  setIsPaymentModalOpen(true);
                }

                if (title === 'Current activity') {
                  router.push('track');
                }
              }}
              isDollar={title === 'Expecting payment'}
            >
              <Image
                src={getSectionTypeIcon(title)}
                alt="Section Type Icon"
                width={24}
                height={24}
              />
            </S.SectionType>
          </S.SectionItem>
        ))}
      </S.SectionItems>
    </S.SectionWrapper>
  );
};
