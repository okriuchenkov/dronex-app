import type { TrackingUpdate } from '@/api';

import s from './FlightEventRow.module.css';

const icons = {
  wind: 'M3 8h10a3 3 0 1 0-3-3M3 12h15a3 3 0 1 1-3 3M3 16h7',
  hold: 'M9 5v14M15 5v14',
};
const title = { wind: 'Headwind', hold: 'Holding position' };

// One thing that happened on the flight; `from` is the Estimated time before it ("moved from …").
export const FlightEventRow = ({ event, from }: { event: TrackingUpdate['events'][number]; from: string }) => {
  const min = `+${Math.max(1, Math.round(event.delayS / 60))} min`;
  return (
    <li className={s.row}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icons[event.kind]} /></svg>
      <div>
        <b>{title[event.kind]}, {min}</b>
        <small>Estimated time moved from {from}</small>
      </div>
      <span className={s.chip}>{min}</span>
    </li>
  );
};
