import styled from '@emotion/styled';

export const PaymentModalWrapper = styled.div`
  position: fixed;
  bottom: 0;
  width: calc(100% - 24px);
  display: flex;
  flex-direction: column;
  height: 475px;
  padding: 10px 12px 32px;
  background-color: #101010;
  gap: 32px;
`;

export const UpperDividerWrapper = styled.div`
  width: 100%;
  display: flex;
  justify-content: center;
  align-items: center;
`;

export const UpperDivider = styled.div`
  width: 44px;
  height: 3px;
  background-color: #fff;
  border-radius: 10px;
`;

export const CreditCardWrapper = styled.div`
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 20px;
`;

export const PaymentTitle = styled.div`
  font-weight: 700;
  font-size: 16px;
  color: #fff;
  text-align: center;
  width: 100%;
`;

export const CreditCard = styled.div`
  width: 100%;
  display: flex;
  flex-direction: column;
`;

export const CreditCardText = styled.div`
  background-color: #323334;
  padding: 8px 16px;
  font-weight: 700;
  display: flex;
  align-items: center;
  font-size: 16px;
  min-height: 54px;
  color: #fff;
`;

export const CVVWrapper = styled.div`
  border: 1px solid #595959;
  border-top: 0;
  border-radius: 0 0 6px 6px;
  min-height: 54px;
  padding: 8px 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
`;

export const CVVText = styled.div`
  color: #8c8c8c;
  font-size: 16px;
  font-weight: 400;
`;

export const PromocodeWrapper = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 3px 16px;
  border-radius: 6px;
  min-height: 44px;
  color: #595959;
  background-color: #323334;
  border: 1px solid #595959;
`;

export const PromocodeText = styled.div`
  color: #8c8c8c;
  font-size: 16px;
  font-weight: 400;
`;

export const PromocodeLinkWrapper = styled.div`
  display: flex;
  align-items: center;
  gap: 16px;
`;

export const VerticalDivider = styled.div`
  width: 1px;
  height: 28px;
  background-color: #595959;
`;

export const AmountWrapper = styled.div`
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
`;

export const AmountText = styled.div`
  display: flex;
  color: #fff;
  width: 100%;
  justify-content: space-between;
  font-size: 16px;
  font-weight: 400;
`;
