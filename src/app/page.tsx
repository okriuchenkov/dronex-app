import Image from 'next/image';
import Link from 'next/link';

import { FooterLink } from '@/components/AuthScreen/AuthScreen';
import s from '@/components/AuthScreen/AuthScreen.module.css';

import logo from '../../public/logo.png';

export default function Onboarding() {
  return (
    <main className={s.onboarding} data-theme="dark">
      <video className={s.video} autoPlay muted loop playsInline preload="auto" poster="/signIn_background.png" aria-hidden>
        <source src="/onboarding.mp4" type="video/mp4" />
      </video>
      <Image src={logo} alt="DRONEX" className={s.logo} priority />
      <h1 className={s.tagline}>Delivering your mail with the power <br />of flight</h1>
      <Link href="/sign" className={s.cta}>Get started</Link>
      <FooterLink text="Have no account?" label="Sign up" href="/register" />
    </main>
  );
}
