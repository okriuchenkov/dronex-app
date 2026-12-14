import Link from 'next/link';
import type { ReactNode } from 'react';

import s from './Section.module.css';

interface SectionProps {
  title: string;
  action?: { label: string; href: string };
  children: ReactNode;
}

export const Section = ({ title, action, children }: SectionProps) => (
  <section className={s.section}>
    <div className={s.head}>
      <h2 className={s.title}>{title}</h2>
      {action && <Link className={s.action} href={action.href}>{action.label}</Link>}
    </div>
    <div className={s.body}>{children}</div>
  </section>
);
