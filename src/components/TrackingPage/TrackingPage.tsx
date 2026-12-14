'use client';


import arrowIcon from '../../../public/arrow_back.svg';
import detailsIcon from '../../../public/dots_icon.svg';
import loaderIcon from '../../../public/loader.svg';

import s from './TrackingPage.module.css';
import Image from 'next/image';
import { useRouter } from 'next/navigation';

export const TrackingPage = () => {
  const router = useRouter();

  return (
    <div className={s.TrackingPageContainer}>
      <div className={s.Background}>
        <video width={430} height={932} autoPlay muted>
          <source src="/track_video.mp4" type="video/mp4" />
        </video>
      </div>
      <div className={s.TrackHeader}>
        <div className={s.IconItem}>
          <Image src={arrowIcon} alt="Arrow Icon" onClick={router.back} />
        </div>
        <span>Live Tracking</span>
        <Image src={detailsIcon} alt="Details Icon" />
      </div>
      <div className={s.Address}>New York, 34, Worth St.</div>
      <div className={s.DeliveryInfoWrapper}>
        <div className={s.DeliveryInfoHeader}>
          <div className={s.EstimatedText}>Estimated time</div>
          <div className={s.TimeText}>5:55 PM</div>
        </div>
        <div className={s.DeliveryStep}>
          <div className={s.DeliveryStepName}>
            <div className={s.SpinLoader}>
              <Image src={loaderIcon} alt="Loader Icon" />
            </div>
            <span>Arriving</span>
          </div>
          <span>6:15 PM</span>
        </div>
      </div>
    </div>
  )
}