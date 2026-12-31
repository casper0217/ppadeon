import "../styles/viewfinder.css";

/**
 * 사진 위에 겹치는 카메라 초점 화면. 장식이라 화면 낭독기에는 읽히지 않는다.
 * 촬영 값은 실제 촬영 정보가 아니며 저장하지 않는다.
 */
export default function CameraViewfinder() {
  return (
    <span className="viewfinder" aria-hidden="true">
      <span className="focusFrame">
        <i />
        <i />
        <i />
        <i />
      </span>
      <span className="focusCross" />
      <span className="cameraInfo">
        <span>F 2.8</span>
        <span>ISO 100</span>
        <span>1/250</span>
      </span>
    </span>
  );
}
