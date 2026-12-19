import Image from 'next/image';
import type { ReactNode } from 'react';

import { Icon } from '../Icon/Icon';

import s from './RefusalList.module.css';

export interface RefusedLine { id: string; image?: string; product: string; variant: string; requested: number; available: number; actions?: ReactNode }

// "Some products are not available": a left bar, a title, the lines that did not fit and what is left of each (checkout and the payment sheet).
export const RefusalList = ({ title, text, lines, footer }: { title: string; text: string; lines: RefusedLine[]; footer?: ReactNode }) => (
  <section className={s.refuse} aria-labelledby="refusal">
    <div className={s.head}>
      <Icon src="/icons/alert.svg" size={24} />
      <div>
        <b id="refusal">{title}</b>
        <span>{text}</span>
      </div>
    </div>
    {lines.map((l) => (
      <div key={l.id} className={s.failed}>
        <div className={s.failedHead}>
          <span className={s.photo}>{l.image && <Image src={l.image} alt="" fill sizes="48px" />}</span>
          <span className={s.grow}><b>{l.product}</b><small>{l.variant}</small></span>
        </div>
        <p className={s.asked}>You asked for {l.requested}. <b>{l.available ? `Only ${l.available} left.` : 'Out of stock.'}</b></p>
        {l.actions}
      </div>
    ))}
    {footer}
  </section>
);
