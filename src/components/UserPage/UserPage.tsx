'use client';

import { useState } from 'react';

import { Header } from '../Header/Header';

import facebookLogo from '../../../public/facebook.svg';
import googleLogo from '../../../public/google.svg';

import s from './UserPage.module.css';
import Image from 'next/image';
import { Button } from '../Button/Button';

export const UserPage = () => {
  const [searchValue, setSearchValue] = useState('');
  const [name, setName] = useState('Julia Mayer');
  const [email, setEmail] = useState('julia_mayer@gmail.com');
  const [isEditMode, setIsEditMode] = useState(false);

  return (
    <div className={s.UserPageContainer}>
      <Header
        searchValue={searchValue}
        setSearchValue={setSearchValue}
        title="Profile"
      />
      <div className={s.UserBodyWrapper}>
        <div className={s.UserInfoSection}>
          <div className={s.UserInfoTitle}>
            <div className={s.Title}>Personal information</div>
            <div className={s.EditButton} onClick={() => setIsEditMode(true)}>
              Edit
            </div>
          </div>
          {isEditMode ? (
            <div className={s.UserData}>
              <input className={s.Input} value={name} onChange={(e) => setName(e.target.value)} />
              <input className={s.Input}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <Button
                text="Save changes"
                onClick={() => setIsEditMode(false)}
              />
            </div>
          ) : (
            <div className={s.UserData}>
              <div className={s.UserDataField}>
                <div className={s.UserDataFieldKey}>Name:</div>
                <div className={s.UserDataFieldValue}>{name}</div>
              </div>
              <div className={s.UserDataField}>
                <div className={s.UserDataFieldKey}>E-mail:</div>
                <div className={s.UserDataFieldValue}>{email}</div>
              </div>
            </div>
          )}

          <div className={s.ConnectedAccountsWrapper}>
            <div className={s.ConnectedAccount}>
              <div className={s.ConnectedAccountBody}>
                <Image
                  src={facebookLogo}
                  alt="facebook logo"
                  width={32}
                  height={32}
                />
              </div>
              <div className={s.ConnectedAccountDetails}>
                <div className={s.ConnectedAccountName}>Facebook</div>
                <div className={`${s.ConnectedAccountState} ${s.Connected}`}>
                  Connected
                </div>
              </div>
            </div>
            <div className={s.ConnectedAccount}>
              <div className={s.ConnectedAccountBody}>
                <Image
                  src={googleLogo}
                  alt="google logo"
                  width={32}
                  height={32}
                />
              </div>
              <div className={s.ConnectedAccountDetails}>
                <div className={s.ConnectedAccountName}>Google</div>
                <div className={s.ConnectedAccountState}>
                  Disconnected
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
