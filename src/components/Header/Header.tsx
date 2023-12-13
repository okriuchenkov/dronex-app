import Image from 'next/image';
import { useState, MouseEvent } from 'react';

import bellIcon from '../../../public/bell_icon.svg';
import menuIcon from '../../../public/menu_icon.svg';
import searchIcon from '../../../public/search_icon.svg';
import homeIcon from '../../../public/home_icon.svg';
import supportIcon from '../../../public/support_icon.svg';
import settingsIcon from '../../../public/settings_icon.svg';
import rateIcon from '../../../public/rate_icon.svg';
import logOutIcon from '../../../public/log_out_icon.svg';
import closeMenuIcon from '../../../public/close_menu_icon.svg';

import * as S from './Header.styled';
import { useRouter } from 'next/router';

interface HeaderProps {
  searchValue: string;
  setSearchValue: (newVal: string) => void;
  withSearch?: boolean;
  title?: string;
}

export const Header = ({
  searchValue,
  setSearchValue,
  withSearch,
  title,
}: HeaderProps) => {
  const router = useRouter();
  const [isMenuActive, setIsMenuActive] = useState(false);

  const showMenu = (e: MouseEvent<HTMLDivElement>, newValue: boolean) => {
    e.preventDefault();
    e.stopPropagation();
    setIsMenuActive(newValue);
  };

  const onRouteClick = (route: string) => {
    router.push(route);
  };

  return (
    <S.Header withSearch={withSearch as boolean}>
      <S.IconsWrapper>
        <S.IconItem>
          <Image src={bellIcon} alt="Bell Icon" />
        </S.IconItem>
        {title && <S.Title>{title}</S.Title>}
        <S.IconItem onClick={(e) => showMenu(e, true)}>
          <Image src={menuIcon} alt="Menu Icon" />
          {isMenuActive && (
            <S.MenuWrapper>
              <S.Menu>
                <S.MenuItem onClick={() => onRouteClick('/home')}>
                  <Image src={homeIcon} alt="Home Page Icon" />
                  <S.MenuItemText>Home page</S.MenuItemText>
                </S.MenuItem>
                <S.MenuItem onClick={() => onRouteClick('/home')}>
                  <Image src={supportIcon} alt="Support Page Icon" />
                  <S.MenuItemText>Support</S.MenuItemText>
                </S.MenuItem>
                <S.MenuItem onClick={() => onRouteClick('/user')}>
                  <Image src={settingsIcon} alt="Settings Page Icon" />
                  <S.MenuItemText>Settings</S.MenuItemText>
                </S.MenuItem>
                <S.MenuItem onClick={() => onRouteClick('/home')}>
                  <Image src={rateIcon} alt="Rate Page Icon" />
                  <S.MenuItemText>Rate Us</S.MenuItemText>
                </S.MenuItem>
                <S.MenuItem onClick={() => onRouteClick('/sign')}>
                  <Image src={logOutIcon} alt="Log Out Icon" />
                  <S.MenuItemText>Log out</S.MenuItemText>
                </S.MenuItem>
                <S.CloseMenuIcon onClick={(e) => showMenu(e, false)}>
                  <Image src={closeMenuIcon} alt="Close Menu Icon" />
                </S.CloseMenuIcon>
              </S.Menu>
            </S.MenuWrapper>
          )}
        </S.IconItem>
      </S.IconsWrapper>
      {withSearch && (
        <>
          <S.HeaderText>
            Stay informed about your <br /> package&apos;s location
          </S.HeaderText>
          <S.SearchWrapper>
            <S.Search
              value={searchValue}
              onChange={(e) => setSearchValue(e.target.value)}
              placeholder="Enter your tracking number"
            />
            <S.SearchIcon>
              <Image
                src={searchIcon}
                alt="Search Icon"
                width={24}
                height={24}
              />
            </S.SearchIcon>
          </S.SearchWrapper>
        </>
      )}
    </S.Header>
  );
};
