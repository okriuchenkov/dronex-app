import styled from '@emotion/styled';

export const Header = styled.div<{ withSearch: boolean }>`
  display: flex;
  flex-direction: column;
  background-color: #101010;
  width: calc(100% - 24px);
  padding: 50px 12px 0;
  color: white;
  height: ${({ withSearch }) => (withSearch ? '220px' : '70px')};
  border-bottom-left-radius: ${({ withSearch }) => (withSearch ? '20px' : '0')};
  border-bottom-right-radius: ${({ withSearch }) =>
    withSearch ? '20px' : '0'};
`;

export const IconsWrapper = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
`;

export const IconItem = styled.div`
  background-color: #323334;
  padding: 6px;
  border-radius: 50%;
  display: flex;
  justify-content: center;
  align-items: center;
  position: relative;
`;

export const HeaderText = styled.div`
  margin-top: 32px;
  margin-bottom: 20px;
  font-size: 20px;
  font-weight: 700;
  line-height: 28px;
`;

export const SearchWrapper = styled.div`
  display: flex;
  position: relative;
  margin-bottom: 24px;
`;

export const SearchIcon = styled.div`
  position: absolute;
  background-color: #fff;
  border-radius: 60px;
  padding: 11px 13px;
  right: 0;
  top: 0;
`;

export const Search = styled.input`
  background-color: #323334;
  border-radius: 60px;
  padding: 3px 16px;
  font-size: 16px;
  font-weight: 400;
  color: #8c8c8c;
  border: none;
  height: 44px;
  width: calc(100% - 32px);
`;

export const MenuWrapper = styled.div`
  position: absolute;
  top: 0;
  right: 0;
`;

export const Menu = styled.div`
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 12px;
  z-index: 3;
  width: 180px;
  background-color: #323334;
  padding: 12px;
  border-radius: 10px;
`;

export const MenuItem = styled.div`
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 12px 16px;
`;

export const MenuItemText = styled.div`
  font-size: 16px;
  font-weight: 400;
`;

export const CloseMenuIcon = styled.div`
  position: absolute;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  top: 6px;
  right: 6px;
  background-color: #3c3d3e;
  padding: 10px;
  display: flex;
  justify-content: center;
  align-items: center;
`;

export const Title = styled.div`
  font-size: 20px;
  font-weight: 700;
`;
