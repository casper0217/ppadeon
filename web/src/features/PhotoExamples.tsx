import { useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { photo } from "../components/fields";

const examples = [
  { id: 1, category: "뷰티", title: "세럼 · 자연광 연출", focus: "50% 52%" },
  { id: 11, category: "패션", title: "스트리트 룩북", focus: "50% 32%" },
  { id: 9, category: "푸드", title: "샐러드 · 탑뷰" },
  { id: 13, category: "리빙", title: "텀블러 · 단독 제품" },
  { id: 12, category: "주얼리", title: "진주 목걸이 · 디테일" },
  { id: 8, category: "디지털", title: "스마트워치 · 컬러 비교" },
  { id: 5, category: "기타", title: "운동화 · 컬러 배경" },
  { id: 2, category: "뷰티", title: "스킨케어 · 소품 연출", focus: "50% 40%" },
];

export default function PhotoExamples({ category = "전체" }) {
  const viewer = useRef<HTMLDialogElement>(null);
  const [index, pick] = useState(0);
  const items = examples.filter(
    (item) => category === "전체" || item.category === category,
  );
  const current = items[index] || items[0];
  const step = (amount: number) =>
    pick((i) => (i + items.length + amount) % items.length);
  if (!current) return null;
  return (
    <section className="photoExamples" aria-label="촬영 예시">
      <h2>{category === "전체" ? "분야별" : category} 촬영 예시</h2>
      <div className="grid">
        {items.map((item, i) => (
          <button
            type="button"
            key={item.id}
            className="folio"
            onClick={() => {
              pick(i);
              viewer.current?.showModal();
            }}
          >
            <img
              src={photo(item.id)}
              alt={item.title}
              style={{ objectPosition: item.focus }}
            />
            <span>
              <b>{item.category}</b>
              {item.title}
            </span>
          </button>
        ))}
      </div>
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
          <strong>{current.category} 촬영 예시</strong>
          <button aria-label="닫기" onClick={() => viewer.current?.close()}>
            <X />
          </button>
        </div>
        <img src={photo(current.id)} alt={current.title} />
        <div className="between">
          <button
            disabled={items.length === 1}
            aria-label="이전 사진"
            onClick={() => step(-1)}
          >
            <ChevronLeft />
          </button>
          <span aria-live="polite">
            {current.title}　{index + 1} / {items.length}
          </span>
          <button
            disabled={items.length === 1}
            aria-label="다음 사진"
            onClick={() => step(1)}
          >
            <ChevronRight />
          </button>
        </div>
      </dialog>
    </section>
  );
}
