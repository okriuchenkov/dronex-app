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

import s from './Header.module.css';
import { useRouter } from 'next/navigation';

import { logout } from '@/api';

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
    <div className={`${s.Header} ${withSearch ? s.WithSearch : ''}`}>
      <div className={s.IconsWrapper}>
        <div className={s.IconItem}>
          <Image src={bellIcon} alt="Bell Icon" />
        </div>
        {title && <div className={s.Title}>{title}</div>}
        <div className={s.IconItem} onClick={(e) => showMenu(e, true)}>
          <Image src={menuIcon} alt="Menu Icon" />
          {isMenuActive && (
            <div className={s.MenuWrapper}>
              <div className={s.Menu}>
                <div className={s.MenuItem} onClick={() => onRouteClick('/home')}>
                  <Image src={homeIcon} alt="Home Page Icon" />
                  <div className={s.MenuItemText}>Home page</div>
                </div>
                <div className={s.MenuItem} onClick={() => onRouteClick('/home')}>
                  <Image src={supportIcon} alt="Support Page Icon" />
                  <div className={s.MenuItemText}>Support</div>
                </div>
                <div className={s.MenuItem} onClick={() => onRouteClick('/profile')}>
                  <Image src={settingsIcon} alt="Settings Page Icon" />
                  <div className={s.MenuItemText}>Settings</div>
                </div>
                <div className={s.MenuItem} onClick={() => onRouteClick('/home')}>
                  <Image src={rateIcon} alt="Rate Page Icon" />
                  <div className={s.MenuItemText}>Rate Us</div>
                </div>
                <div className={s.MenuItem} onClick={() => { logout(); onRouteClick('/sign'); }}>
                  <Image src={logOutIcon} alt="Log Out Icon" />
                  <div className={s.MenuItemText}>Log out</div>
                </div>
                <div className={s.CloseMenuIcon} onClick={(e) => showMenu(e, false)}>
                  <Image src={closeMenuIcon} alt="Close Menu Icon" />
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
      {withSearch && (
        <>
          <div className={s.HeaderText}>
            Stay informed about your <br /> package&apos;s location
          </div>
          <div className={s.SearchWrapper}>
            <input className={s.Search}
              value={searchValue}
              onChange={(e) => setSearchValue(e.target.value)}
              placeholder="Enter your tracking number"
            />
            <div className={s.SearchIcon}>
              <Image
                src={searchIcon}
                alt="Search Icon"
                width={24}
                height={24}
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
};
