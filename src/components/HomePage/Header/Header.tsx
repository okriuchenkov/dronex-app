import Image from 'next/image';

import bellIcon from '../../../../public/bell_icon.svg';
import menuIcon from '../../../../public/menu_icon.svg';
import searchIcon from '../../../../public/search_icon.svg';

import * as S from './Header.styled';

interface HeaderProps {
  searchValue: string;
  setSearchValue: (newVal: string) => void;
}

export const Header = ({ searchValue, setSearchValue }: HeaderProps) => (
  <S.Header>
    <S.IconsWrapper>
      <S.IconItem>
        <Image src={bellIcon} alt="Bell Icon" />
      </S.IconItem>
      <S.IconItem>
        <Image src={menuIcon} alt="Menu Icon" />
      </S.IconItem>
    </S.IconsWrapper>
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
        <Image src={searchIcon} alt="Search Icon" width={24} height={24} />
      </S.SearchIcon>
    </S.SearchWrapper>
  </S.Header>
);
