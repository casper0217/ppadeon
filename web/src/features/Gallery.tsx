import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { worksFor, worksOf } from "../components/studio";

/** 상품 페이지 왼쪽의 큰 사진과 작은 사진 목록 */
export default function Gallery({ studio, product }) {
  const own = worksFor(studio, product);
  // 이 상품의 사진이 아직 없으면 대표 사진만 보여 준다.
  const works = own.length ? own : worksOf(studio).slice(0, 1);
  const [index, pick] = useState(0);
  const strip = useRef<HTMLDivElement>(null);
  const current = works[index];
  // 고른 작은 사진이 목록 밖에 있으면 목록만 옆으로 움직인다.
  useEffect(() => {
    const list = strip.current;
    const thumb = list?.children[index] as HTMLElement | undefined;
    if (list && thumb)
      list.scrollTo({
        left: thumb.offsetLeft - (list.clientWidth - thumb.offsetWidth) / 2,
        behavior: "smooth",
      });
  }, [index]);
  const step = (amount: number) =>
    pick((index + works.length + amount) % works.length);
  return (
    <section className="gallery" aria-label={product + " 사진"}>
      <img
        src={current.src}
        alt={[studio.name, current.category, current.shot]
          .filter(Boolean)
          .join(" ")}
      />
      <p>
        <span>
          {[current.category, current.shot].filter(Boolean).join(" · ")}
        </span>
        <span aria-live="polite">
          {index + 1} / {works.length}
        </span>
      </p>
      <div className="photoStrip">
        <button aria-label="이전 사진" onClick={() => step(-1)}>
          <ChevronLeft size={20} />
        </button>
        <div ref={strip}>
          {works.map((work, i) => (
            <button
              key={work.src}
              aria-label={`사진 ${i + 1} 보기`}
              aria-pressed={i === index}
              onClick={() => pick(i)}
            >
              <img src={work.src} alt="" />
            </button>
          ))}
        </div>
        <button aria-label="다음 사진" onClick={() => step(1)}>
          <ChevronRight size={20} />
        </button>
      </div>
    </section>
  );
}
