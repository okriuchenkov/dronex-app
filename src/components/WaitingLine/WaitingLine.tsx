import s from './WaitingLine.module.css';

// «All drones are busy. Takeoff in about 4 min.» on the order screen and in the address-change preview (quote.takeoffInMinutes > 0).
export const WaitingLine = ({ minutes, inCard }: { minutes: number; inCard?: boolean }) => (
  <p className={`${s.wait} ${inCard ? s.inCard : ''}`} role="status">
    <b>All drones are busy. Takeoff in about {minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ''}`}.</b>
    <span>This time is an estimate. It is fixed only when you pay.</span>
  </p>
);
