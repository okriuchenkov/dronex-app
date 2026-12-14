'use client';

import { useState } from 'react';
import Image from 'next/image';
import { useRouter } from 'next/navigation';

import { login } from '@/api';

import { Button } from '../Button/Button';
import { Input } from '../Input/Input';

import facebookSrc from '../../../public/facebook.svg';
import googleSrc from '../../../public/google.svg';
import s from './SignInPage.module.css';

export const SignInPage = () => {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const onSignUp = () => {
    router.push('/register');
  };

  const onRestore = () => {
    router.push('/restore');
  };

  const onHome = async () => {
    await login(email, password);
    router.push('/home');
  };

  return (
    <div className={s.SignInContainer}>
      <div className={s.SignInForm}>
        <div className={s.ParagraphText}>Sign In</div>
        <div className={s.Inputs}>
          <Input
            value={email}
            onChange={setEmail}
            type="email"
            placeholder="E-mail"
          />
          <div className={s.PasswordInput}>
            <Input
              value={password}
              onChange={setPassword}
              type="password"
              placeholder="Password"
            />
            <div className={s.ForgotPasswordText} onClick={onRestore}>
              Forgot password?
            </div>
          </div>
        </div>
        <Button
          disabled={email.length === 0 || password.length === 0}
          onClick={onHome}
          text="Next"
        />
        <div className={s.Policy}>
          <div className={s.AgreeText}>By continuing, I agree to</div>
          <div className={s.PolicyLink}>Privacy Policy and Terms of Use</div>
        </div>
        <div className={s.AlternativeSignIn}>
          <div className={s.AlternativeSignInTitle}>Or Log In using</div>
          <div className={s.AlternativeSignInOptions}>
            <div className={s.AlternativeSignInOption}>
              <Image src={facebookSrc} alt="facebook logo" />
              <div className={s.AlternativeSignInOptionText}>
                Facebook
              </div>
            </div>
            <div className={s.AlternativeSignInOption}>
              <Image src={googleSrc} alt="google logo" />
              <div className={s.AlternativeSignInOptionText}>
                Google
              </div>
            </div>
          </div>
        </div>
        <div className={s.Account}>
          <div className={s.AccountText}>Have no account?</div>
          <div className={s.SignUpText} onClick={onSignUp}>Sign up</div>
        </div>
      </div>
    </div>
  );
};
