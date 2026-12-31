import { Bookmark } from "lucide-react";
import CameraViewfinder from "./CameraViewfinder";
import StudioBookmark from "./StudioBookmark";
import { representativeWork, type StudioProfile } from "./studio";
import "../styles/recommend.css";

type Props = {
  studio: StudioProfile & { city: string; savedCount?: number };
  saved: boolean;
  open: () => void;
  /** 없으면 저장할 수 없는 계정이라 북마크를 보여 주지 않는다. */
  bookmark?: () => void;
};

export default function StudioRecommendationCard({
  studio,
  saved,
  open,
  bookmark,
}: Props) {
  const work = representativeWork(studio);
  return (
    <li className="recommendCard">
      <button className="recommendLink" onClick={open}>
        <span className="focusPhoto">
          <img
            src={work.src}
            alt={[studio.name, work.note, work.cut].filter(Boolean).join(" ")}
            loading="lazy"
            // 사람이 나온 세로 사진은 상품이 있는 위쪽을 기준으로 맞춘다.
            style={{ objectPosition: work.cut === "모델컷" ? "50% 30%" : "50%" }}
          />
          <CameraViewfinder />
        </span>
        <b>{studio.name}</b>
        <span className="recommendMeta">
          {studio.city} ·{" "}
          <Bookmark size={15} role="img" aria-label="저장됨" />{" "}
          {(studio.savedCount || 0).toLocaleString("ko-KR")}
        </span>
      </button>
      {bookmark && (
        <StudioBookmark name={studio.name} saved={saved} toggle={bookmark} />
      )}
    </li>
  );
}
