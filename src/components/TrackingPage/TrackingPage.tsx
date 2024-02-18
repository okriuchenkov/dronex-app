import { createGlobalStyle } from 'styled-components';

import arrowIcon from '../../../public/arrow_back.svg';
import detailsIcon from '../../../public/dots_icon.svg';
import loaderIcon from '../../../public/loader.svg';

import * as S from './TrackingPage.styled';
import Image from 'next/image';
import { useRouter } from 'next/router';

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

export const TrackingPage = () => {
  const router = useRouter();

  return (
    <S.TrackingPageContainer>
      <GlobalStyle />
      <S.Background>
        <video width={430} height={932} autoPlay muted>
          <source src="/track_video.mp4" type="video/mp4" />
        </video>
      </S.Background>
      <S.TrackHeader>
        <S.IconItem>
          <Image src={arrowIcon} alt="Arrow Icon" onClick={router.back} />
        </S.IconItem>
        <span>Live Tracking</span>
        <Image src={detailsIcon} alt="Details Icon" />
      </S.TrackHeader>
      <S.Address>New York, 34, Worth St.</S.Address>
      <S.DeliveryInfoWrapper>
        <S.DeliveryInfoHeader>
          <S.EstimatedText>Estimated time</S.EstimatedText>
          <S.TimeText>5:55 PM</S.TimeText>
        </S.DeliveryInfoHeader>
        <S.DeliveryStep>
          <S.DeliveryStepName>
            <S.SpinLoader>
              <Image src={loaderIcon} alt="Loader Icon" />
            </S.SpinLoader>
            <span>Arriving</span>
          </S.DeliveryStepName>
          <span>6:15 PM</span>
        </S.DeliveryStep>
      </S.DeliveryInfoWrapper>
    </S.TrackingPageContainer>
  )
}