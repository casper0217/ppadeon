import { ChevronLeft, ChevronRight } from "lucide-react";

/** 메인페이지 섹션 제목 오른쪽의 전체 목록 버튼과 좌우 화살표 */
export default function SectionNavigation({
  label,
  target,
  more,
  move,
  first = false,
  last = false,
}: {
  label: string;
  /** 화살표가 넘기는 대상. 화면 낭독기가 '이전 추천'처럼 읽는다. */
  target: string;
  more: () => void;
  /** 넘길 것이 없으면 화살표를 보여 주지 않는다. */
  move?: (direction: 1 | -1) => void;
  first?: boolean;
  last?: boolean;
}) {
  return (
    <div className="row">
      <button className="more" onClick={more}>
        {label} <ChevronRight size={16} />
      </button>
      {move && (
        <>
          <button
            className="round"
            aria-label={"이전 " + target}
            disabled={first}
            onClick={() => move(-1)}
          >
            <ChevronLeft />
          </button>
          <button
            className="round"
            aria-label={"다음 " + target}
            disabled={last}
            onClick={() => move(1)}
          >
            <ChevronRight />
          </button>
        </>
      )}
    </div>
  );
}
