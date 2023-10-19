import { createGlobalStyle } from 'styled-components';
import { useState } from 'react';
import Image from 'next/image';
import { useRouter } from 'next/router';

import { Button } from '../Button/Button';
import { Input } from '../Input/Input';

import * as S from './RestorePasswordPage.styled';

const GlobalStyle = createGlobalStyle`
  @font-face {
    font-family: 'Kallisto';
    src: url('../../../public/fonts/kallisto.otf') format('otf');
  }

  body {
    margin: 0;
    font-family: 'Kallisto', sans-serif;
  }
`;

export const RestorePasswordPage = () => {
  const router = useRouter();
  const [email, setEmail] = useState('');

  const onSignIn = () => {
    router.push('/sign');
  };

  return (
    <S.RegisterContainer>
      <GlobalStyle />
      <S.RegisterForm>
        <S.ParagraphText>Restore the Password</S.ParagraphText>
        <S.InfoText>
          Enter the e-mail provided upon registration - we will send you
          password recovery link
        </S.InfoText>
        <S.Actions>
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
        </S.Actions>
        <S.Account>
          <S.AccountText>Remembered the password</S.AccountText>
          <S.SignUpText onClick={onSignIn}>Return</S.SignUpText>
        </S.Account>
      </S.RegisterForm>
    </S.RegisterContainer>
  );
};
