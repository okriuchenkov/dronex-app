import styled from '@emotion/styled';

export const TrackingPageContainer = styled.div`
  height: 100vh;
  width: 100vw;
  display: flex;
  flex-direction: column;
  align-items: center;
  background-color: #323334;
  position: relative;
`;

export const TrackHeader = styled.div`
  display: flex;
  justify-content: space-around;
  align-items: center;
  width: 100%;
  margin-top: 54px;
  z-index: 2;

  span {
    color: white;
  }
`;

export const Address = styled.div`
  position: absolute;
  top: 170px;
  color: white;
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

export const Background = styled.div`
  width: 100%;
  height: 100%;
  position: absolute;
  z-index: 0;
`;

export const DeliveryInfoWrapper = styled.div`
  display: flex;
  flex-direction: column;
  position: absolute;
  bottom: 0;
  background-color: #101010;
  color: white;
  width: calc(100% - 24px);
  padding: 32px 12px 12px;
  gap: 20px;
  border-top-right-radius: 10px;
  border-top-left-radius: 10px;
`;

export const DeliveryInfoHeader = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
`

export const EstimatedText = styled.div`
  font-size: 16px;
  font-weight: bold;
`;

export const TimeText = styled.div`
  font-size: 24px;
  font-weight: bold;
`;

export const DeliveryStep = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background-color: #404040;
  border-radius: 10px;
  color: white;
  font-weight: bold;
  font-size: 16px;
`;

export const DeliveryStepName = styled.div`
  display: flex;
  gap: 12px;
  align-items: center;
`;

export const SpinLoader = styled.div`
  animation: spin 1s linear infinite;
  @keyframes spin {
  0% {
    transform: rotate(0deg);
  }
  100% {
    transform: rotate(360deg);
  }
  }
`;


