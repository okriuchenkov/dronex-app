'use client';

import Image from 'next/image';
import { useRouter } from 'next/navigation';

import { Button } from '../components/Button/Button';

import Logo from '../../public/logo.png';
import s from './page.module.css';

const Home = () => {
  const router = useRouter();
  const onSignUp = () => {
    router.push('/register');
  };

  return (
    <div className={s.HomeBackground}>
      <div className={s.HomeContainer}>
        <div className={s.Logo}>
          <Image src={Logo} alt="dronex logo" />
        </div>
        <div className={s.HomeForm}>
          <div className={s.ParagraphText}>
            Delivering your mail <br /> with the power <br />
            of flight
          </div>
          <div className={s.HomeBody}>
            <Button onClick={onSignUp} text="Get started" />
            <div className={s.NoAccount}>
              <div className={s.NoAccountText}>Have no account?</div>
              <div className={s.HomeText} onClick={onSignUp}>Sign up</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Home;
