'use client';

import { useState } from 'react';
import Image from 'next/image';
import { useRouter } from 'next/navigation';

import { register } from '@/api';

import { Button } from '../Button/Button';
import { Input } from '../Input/Input';

import facebookSrc from '../../../public/facebook.svg';
import googleSrc from '../../../public/google.svg';
import s from './RegisterPage.module.css';

export const RegisterPage = () => {
  const router = useRouter();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const onLogIn = () => {
    router.push('/sign');
  };

  const onRegister = async () => {
    await register(name, email, password);
    router.push('/home');
  };

  return (
    <div className={s.RegisterContainer}>
      <div className={s.RegisterForm}>
        <div className={s.ParagraphText}>Create account</div>
        <div className={s.Inputs}>
          <Input
            value={name}
            onChange={setName}
            type="text"
            placeholder="Name"
          />
          <Input
            value={email}
            onChange={setEmail}
            type="email"
            placeholder="E-mail"
          />
          <Input
            value={password}
            onChange={setPassword}
            type="password"
            placeholder="Password"
          />
        </div>
        <Button
          disabled={
            name.length === 0 || email.length === 0 || password.length === 0
          }
          onClick={onRegister}
          text="Next"
        />
        <div className={s.Policy}>
          <div className={s.AgreeText}>By continuing, I agree to</div>
          <div className={s.PolicyLink}>Privacy Policy and Terms of Use</div>
        </div>
        <div className={s.AlternativeSignUp}>
          <div className={s.AlternativeSignUpTitle}>Or Sign Up using</div>
          <div className={s.AlternativeSignUpOptions}>
            <div className={s.AlternativeSignUpOption}>
              <Image src={facebookSrc} alt="facebook logo" />
              <div className={s.AlternativeSignUpOptionText}>
                Facebook
              </div>
            </div>
            <div className={s.AlternativeSignUpOption}>
              <Image src={googleSrc} alt="google logo" />
              <div className={s.AlternativeSignUpOptionText}>
                Google
              </div>
            </div>
          </div>
        </div>
        <div className={s.Account}>
          <div className={s.AccountText}>Already have an account</div>
          <div className={s.LogInText} onClick={onLogIn}>Log in</div>
        </div>
      </div>
    </div>
  );
};
