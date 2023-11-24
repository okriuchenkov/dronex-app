import styled from '@emotion/styled';

export const SectionWrapper = styled.div`
  display: flex;
  flex-direction: column;
  padding: 0 12px;
  gap: 20px;
  align-items: center;
`;

export const SectionTitle = styled.div`
  color: #fff;
  font-size: 16px;
  font-weight: 700;
  width: 100%;
`;

export const SectionItems = styled.div`
  display: flex;
  flex-direction: column;
  gap: 20px;
  width: 100%;
  align-items: center;
`;

export const SectionItem = styled.div`
  display: flex;
  position: relative;
  max-height: 80px;
  width: calc(100% - 40px);
  padding: 16px 20px;
  align-items: flex-start;
  border-radius: 12px;
  background-color: #3c3d3e;
`;

export const SectionItemBody = styled.div`
  display: flex;
  align-items: flex-start;
  gap: 16px;
`;

export const SectionItemIcon = styled.div`
  background-color: #fff;
  padding: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
`;

export const SectionItemInfo = styled.div`
  display: flex;
  flex-direction: column;
  gap: 7px;
  align-items: flex-start;
`;

export const SectionItemCarrierName = styled.div`
  font-size: 14px;
  font-weight: 400;
  color: #fff;
`;

export const SectionItemCarrierDescription = styled.div`
  display: flex;
  gap: 12px;
  align-items: flex-start;
`;

export const SectionItemCarrierNumber = styled.div`
  font-size: 16px;
  font-weight: 700;
  color: #fff;
`;

export const SectionItemCarrierTime = styled.div`
  background-color: #595959;
  padding: 2px 4px;
  border-radius: 60px;
  font-size: 13px;
  font-weight: 400;
  color: #fff;
`;

export const SectionItemCarrierDate = styled.div`
  color: #8c8c8c;
  font-size: 14px;
  font-weight: 400;
`;

export const SectionType = styled.div<{ isDollar: boolean }>`
  background-color: ${({ isDollar }) => (isDollar ? '#BA1B1D' : 'none')};
  position: absolute;
  top: 0;
  right: 0;
  border: ${({ isDollar }) => (isDollar ? 'none' : '1px solid #fff')};
  border-radius: 60px;
  padding: 10px;
  display: flex;
  justify-content: center;
  align-items: center;
`;
