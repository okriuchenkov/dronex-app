import styled from '@emotion/styled';

export const Header = styled.div`
  display: flex;
  flex-direction: column;
  background-color: #101010;
  width: calc(100% - 24px);
  padding: 50px 12px 0;
  color: white;
  height: 220px;
  border-bottom-left-radius: 20px;
  border-bottom-right-radius: 20px;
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
