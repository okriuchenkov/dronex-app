import { createGlobalStyle } from 'styled-components';
import { useState } from 'react';

import { Header } from '../Header/Header';

import facebookLogo from '../../../public/facebook.svg';
import googleLogo from '../../../public/google.svg';

import * as S from './UserPage.styled';
import Image from 'next/image';
import { Button } from '../Button/Button';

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

export const UserPage = () => {
  const [searchValue, setSearchValue] = useState('');
  const [name, setName] = useState('Julia Mayer');
  const [email, setEmail] = useState('julia_mayer@gmail.com');
  const [isEditMode, setIsEditMode] = useState(false);

  return (
    <S.UserPageContainer>
      <GlobalStyle />
      <Header
        searchValue={searchValue}
        setSearchValue={setSearchValue}
        title="Profile"
      />
      <S.UserBodyWrapper>
        <S.UserInfoSection>
          <S.UserInfoTitle>
            <S.Title>Personal information</S.Title>
            <S.EditButton onClick={() => setIsEditMode(true)}>
              Edit
            </S.EditButton>
          </S.UserInfoTitle>
          {isEditMode ? (
            <S.UserData>
              <S.Input value={name} onChange={(e) => setName(e.target.value)} />
              <S.Input
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <Button
                text="Save changes"
                onClick={() => setIsEditMode(false)}
              />
            </S.UserData>
          ) : (
            <S.UserData>
              <S.UserDataField>
                <S.UserDataFieldKey>Name:</S.UserDataFieldKey>
                <S.UserDataFieldValue>{name}</S.UserDataFieldValue>
              </S.UserDataField>
              <S.UserDataField>
                <S.UserDataFieldKey>E-mail:</S.UserDataFieldKey>
                <S.UserDataFieldValue>{email}</S.UserDataFieldValue>
              </S.UserDataField>
            </S.UserData>
          )}

          <S.ConnectedAccountsWrapper>
            <S.ConnectedAccount>
              <S.ConnectedAccountBody>
                <Image
                  src={facebookLogo}
                  alt="facebook logo"
                  width={32}
                  height={32}
                />
              </S.ConnectedAccountBody>
              <S.ConnectedAccountDetails>
                <S.ConnectedAccountName>Facebook</S.ConnectedAccountName>
                <S.ConnectedAccountState isConnected>
                  Connected
                </S.ConnectedAccountState>
              </S.ConnectedAccountDetails>
            </S.ConnectedAccount>
            <S.ConnectedAccount>
              <S.ConnectedAccountBody>
                <Image
                  src={googleLogo}
                  alt="google logo"
                  width={32}
                  height={32}
                />
              </S.ConnectedAccountBody>
              <S.ConnectedAccountDetails>
                <S.ConnectedAccountName>Google</S.ConnectedAccountName>
                <S.ConnectedAccountState isConnected={false}>
                  Disconnected
                </S.ConnectedAccountState>
              </S.ConnectedAccountDetails>
            </S.ConnectedAccount>
          </S.ConnectedAccountsWrapper>
        </S.UserInfoSection>
      </S.UserBodyWrapper>
    </S.UserPageContainer>
  );
};
