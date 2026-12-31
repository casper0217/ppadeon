import { useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import ShootingTypeCard from "./ShootingTypeCard";
import { shootingTypes as types } from "./shootingTypeData";
import "../styles/shooting-types.css";

const notice =
  "AI로 만든 예시 사진이며 실제 스튜디오의 촬영 실적이 아닙니다.";

export default function ShootingTypes() {
  const [index, pick] = useState(0);
  const viewer = useRef<HTMLDialogElement>(null);
  const current = types[index];
  const pair = types.filter(
    (t) => current.pairWith && (t === current || t.id === current.pairWith),
  );
  const step = (amount: number) =>
    pick((i) => (i + types.length + amount) % types.length);
  return (
    <section className="shootingTypes" aria-labelledby="shooting-types-title">
      <h2 id="shooting-types-title">사진으로 보는 촬영 용어</h2>
      <p className="shootingNotice">{notice}</p>
      <ul>
        {types.map((type, i) => (
          <ShootingTypeCard
            key={type.id}
            type={type}
            open={() => {
              pick(i);
              viewer.current?.showModal();
            }}
          />
        ))}
      </ul>
      <dialog
        ref={viewer}
        className="shootingViewer"
        aria-label="촬영 용어 사진 확대"
        onClick={(e) => {
          if (e.target === viewer.current) viewer.current.close();
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight") step(1);
          if (e.key === "ArrowLeft") step(-1);
        }}
      >
        <div className="shootingStage">
          <img src={current.imageUrl} alt={current.imageAlt} />
          <button
            className="prev"
            aria-label="이전 사진"
            onClick={() => step(-1)}
          >
            <ChevronLeft />
          </button>
          <button className="next" aria-label="다음 사진" onClick={() => step(1)}>
            <ChevronRight />
          </button>
          <button
            className="close"
            aria-label="닫기"
            onClick={() => viewer.current?.close()}
          >
            <X />
          </button>
        </div>
        <div className="shootingCaption">
          <div aria-live="polite">
            <h3>{current.title}</h3>
            <p>{current.description}</p>
          </div>
          {pair.length > 1 && (
            <div
              className="shootingPair"
              role="group"
              aria-label="같은 상품으로 비교"
            >
              {pair.map((t) => (
                <button
                  key={t.id}
                  aria-pressed={t === current}
                  onClick={() => pick(types.indexOf(t))}
                >
                  {t.title}
                </button>
              ))}
            </div>
          )}
          <small>
            {index + 1} / {types.length} · {notice}
          </small>
        </div>
      </dialog>
    </section>
  );
}
