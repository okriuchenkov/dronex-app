import styled from '@emotion/styled';

export const UserPageContainer = styled.div`
  height: 100vh;
  width: 100vw;
  display: flex;
  flex-direction: column;
  align-items: center;
  background-color: #323334;
`;

export const UserBodyWrapper = styled.div`
  padding: 20px 12px;
  display: flex;
  flex-direction: column;
  width: calc(100% - 24px);
`;

export const UserInfoSection = styled.div`
  display: flex;
  flex-direction: column;
  gap: 20px;
`;

export const UserInfoTitle = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
`;

export const Title = styled.div`
  font-size: 16px;
  font-weight: 700;
  color: #fff;
`;

export const EditButton = styled.div`
  color: #b91a1d;
  font-size: 16px;
  font-weight: 500;
  border-bottom: 1px solid #b91a1d;
  padding-bottom: 4px;
`;

export const UserData = styled.div`
  display: flex;
  flex-direction: column;
  gap: 20px;
  align-items: center;
`;

export const UserDataField = styled.div`
  display: flex;
  gap: 68px;
  width: 100%;
`;

export const UserDataFieldKey = styled.div`
  color: #8c8c8c;
  font-weight: 400;
  font-size: 16px;
`;

export const UserDataFieldValue = styled.div`
  color: #ffffff;
  font-weight: 400;
  font-size: 16px;
`;

export const ConnectedAccountsWrapper = styled.div`
  display: flex;
  gap: 10px;
  width: 100%;
`;

export const ConnectedAccount = styled.div`
  display: flex;
  flex: 0.5;
  padding: 8px 16px;
  border-radius: 8px;
  gap: 8px;
  border: 1px solid #595959;
`;

export const ConnectedAccountBody = styled.div`
  display: flex;
  gap: 8px;
  align-items: center;
`;

export const ConnectedAccountDetails = styled.div`
  display: flex;
  flex-direction: column;
  gap: 2px;
`;

export const ConnectedAccountName = styled.div`
  font-size: 14px;
  font-weight: 500;
  color: #fff;
`;

export const ConnectedAccountState = styled.div<{ isConnected: boolean }>`
  font-size: 12px;
  font-weight: 400;
  color: ${({ isConnected }) => (isConnected ? '#008000' : '#8C8C8C')};
`;

export const Input = styled.input`
  border: 1px solid #595959;
  padding: 8px 16px;
  border-radius: 6px;
  width: calc(100% - 24px);
  font-size: 16px;
  font-weight: 400;
  color: #fff;
  background-color: #323334;
`;
