import { useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { startingPrice } from "../components/ServicePrices";
import { categoriesOf, mixedWorks } from "../components/studio";

const PAGE = 12;

/** 스튜디오가 올린 작업 사진을 분야별로 섞어 보여 주고 해당 스튜디오로 연결한다. */
export default function StudioWorks({ studios, cats, openStudio }) {
  const viewer = useRef<HTMLDialogElement>(null);
  const [index, pick] = useState(0);
  const [limit, more] = useState(PAGE);
  const works = useMemo(() => mixedWorks<any>(studios, cats), [studios, cats]);
  const shown = works.slice(0, limit);
  const current = shown[index] || shown[0];
  if (!current) return null;
  const step = (amount: number) =>
    pick((i) => (i + shown.length + amount) % shown.length);
  return (
    <section className="photoExamples" aria-label="촬영 예시">
      <h2>분야별 촬영 예시</h2>
      <p className="hint">
        {current.studio.isFictional ? "시연용 참고 사진입니다. 사진을 눌러 가상 업체를 살펴보세요." : "사진을 누르면 촬영한 스튜디오를 확인할 수 있습니다."}
      </p>
      <div className="grid">
        {shown.map((work, i) => (
          <button
            type="button"
            key={work.studio.id + ":" + work.src}
            className="folio"
            onClick={() => {
              pick(i);
              viewer.current?.showModal();
            }}
          >
            <img
              src={work.src}
              alt={work.category + " 촬영 예시"}
              loading="lazy"
            />
            <span>
              <b>{work.category}</b>
              {work.shot}
            </span>
          </button>
        ))}
      </div>
      {limit < works.length && (
        <button className="soft moreWorks" onClick={() => more(limit + PAGE)}>
          예시 더보기
        </button>
      )}
      <dialog
        ref={viewer}
        aria-label="촬영 예시 확대"
        onClick={(e) => {
          if (e.target === viewer.current) viewer.current.close();
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight") step(1);
          if (e.key === "ArrowLeft") step(-1);
        }}
      >
        <div className="between">
          <strong>
            {current.category} · {current.shot}
          </strong>
          <button aria-label="닫기" onClick={() => viewer.current?.close()}>
            <X />
          </button>
        </div>
        <img src={current.src} alt={current.category + " 촬영 예시"} />
        <div className="between workBy">
          <button aria-label="이전 사진" onClick={() => step(-1)}>
            <ChevronLeft />
          </button>
          <div aria-live="polite">
            <small>{current.studio.isFictional ? "가상 스튜디오" : "촬영 스튜디오"}</small>
            <button
              className="studioLink"
              onClick={() => {
                viewer.current?.close();
                openStudio(current.studio, current.index);
              }}
            >
              {current.studio.name}
              <ChevronRight size={18} />
            </button>
            <span>
              {categoriesOf(current.studio).join(" · ")}
              {" | "}
              {startingPrice(current.studio)}
            </span>
          </div>
          <button aria-label="다음 사진" onClick={() => step(1)}>
            <ChevronRight />
          </button>
        </div>
      </dialog>
    </section>
  );
}
