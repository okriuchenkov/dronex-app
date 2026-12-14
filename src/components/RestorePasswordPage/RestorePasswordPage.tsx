'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';

import { Button } from '../Button/Button';
import { Input } from '../Input/Input';

import s from './RestorePasswordPage.module.css';

export const RestorePasswordPage = () => {
  const router = useRouter();
  const [email, setEmail] = useState('');

  const onSignIn = () => {
    router.push('/sign');
  };

  return (
    <div className={s.RegisterContainer}>
      <div className={s.RegisterForm}>
        <div className={s.ParagraphText}>Restore the Password</div>
        <div className={s.InfoText}>
          Enter the e-mail provided upon registration - we will send you
          password recovery link
        </div>
        <div className={s.Actions}>
          <Input
            value={email}
            onChange={setEmail}
            type="email"
            placeholder="E-mail"
          />
          <Button
            disabled={email.length === 0}
            onClick={() => console.log('test')}
            text="Send"
          />
        </div>
        <div className={s.Account}>
          <div className={s.AccountText}>Remembered the password</div>
          <div className={s.SignUpText} onClick={onSignIn}>Return</div>
        </div>
      </div>
    </div>
  );
};
