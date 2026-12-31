import { Bookmark } from "lucide-react";
import "../styles/viewfinder.css";

/** 사진 오른쪽 위에 놓는 저장 버튼 */
export default function StudioBookmark({
  name,
  saved,
  toggle,
}: {
  name: string;
  saved: boolean;
  toggle: () => void;
}) {
  return (
    <button
      className="studioBookmark"
      aria-label={name + " 저장"}
      aria-pressed={saved}
      onClick={toggle}
    >
      <Bookmark size={26} fill={saved ? "currentColor" : "none"} />
    </button>
  );
}
