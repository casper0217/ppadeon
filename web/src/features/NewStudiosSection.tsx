import { useEffect, useRef, useState } from "react";
import NewStudioCard, { type NewStudio } from "../components/NewStudioCard";
import SectionNavigation from "../components/SectionNavigation";
import "../styles/new-studios.css";

const DURATION = 380;
const easeInOut = (t: number) =>
  t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;

/** 메인페이지의 신규 입점 스튜디오. 보일 곳은 backend/new-studios.json에서 정한다. */
export default function NewStudiosSection({
  studios,
  saved,
  openStudio,
  bookmark,
  more,
}: {
  studios: NewStudio[];
  saved: number[];
  openStudio: (studio: NewStudio) => void;
  /** 없으면 저장할 수 없는 계정이라 북마크를 보여 주지 않는다. */
  bookmark?: (id: number) => void;
  more: () => void;
}) {
  const list = useRef<HTMLUListElement>(null);
  const frame = useRef(0);
  const goal = useRef<number | null>(null);
  const [view, look] = useState({ page: 0, pages: 1, size: 2 });
  const [near, approach] = useState(false);

  /** 한 화면에 보이는 카드 수와 넘기는 거리를 실제 화면에서 잰다. */
  function measure() {
    const el = list.current!;
    const [a, b] = el.children as unknown as HTMLElement[];
    const step = b ? b.offsetLeft - a.offsetLeft : el.clientWidth;
    const size = Math.max(1, Math.round(el.clientWidth / step));
    return { size, width: step * size };
  }
  function update() {
    const el = list.current;
    if (!el) return;
    const { size, width } = measure();
    const pages = Math.ceil(el.children.length / size);
    const page =
      goal.current ?? Math.min(pages - 1, Math.round(el.scrollLeft / width));
    look((v) =>
      v.page === page && v.pages === pages && v.size === size
        ? v
        : { page, pages, size },
    );
  }
  function stop() {
    cancelAnimationFrame(frame.current);
    goal.current = null;
    list.current?.style.removeProperty("scroll-snap-type");
  }
  function move(direction: 1 | -1) {
    const el = list.current!;
    const { width } = measure();
    const page = Math.min(view.pages - 1, Math.max(0, view.page + direction));
    stop();
    const from = el.scrollLeft;
    const to = Math.min(page * width, el.scrollWidth - el.clientWidth);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      el.scrollLeft = to;
      return;
    }
    goal.current = page;
    // 넘어가는 동안 자리 맞춤이 끼어들지 않게 한다.
    el.style.scrollSnapType = "none";
    update();
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / DURATION));
      el.scrollLeft = from + (to - from) * easeInOut(t);
      if (t < 1) frame.current = requestAnimationFrame(tick);
      else {
        stop();
        update();
      }
    };
    frame.current = requestAnimationFrame(tick);
  }

  useEffect(() => {
    const el = list.current;
    if (!el) return;
    const resize = new ResizeObserver(update);
    resize.observe(el);
    const watch = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        approach(true);
        watch.disconnect();
      },
      { rootMargin: "400px" },
    );
    watch.observe(el);
    return () => {
      resize.disconnect();
      watch.disconnect();
      cancelAnimationFrame(frame.current);
    };
  }, [studios.length]);

  if (!studios.length) return null;
  return (
    <section className="newStudios" aria-labelledby="new-studios-title">
      <div className="between">
        <h2 id="new-studios-title">신규 입점 스튜디오</h2>
        <SectionNavigation
          label="더보기"
          target="신규 스튜디오"
          more={more}
          move={view.pages > 1 ? move : undefined}
          first={view.page === 0}
          last={view.page === view.pages - 1}
        />
      </div>
      <ul ref={list} onScroll={update} onPointerDown={stop} onWheel={stop}>
        {studios.map((studio, i) => (
          <NewStudioCard
            key={studio.id}
            studio={studio}
            saved={saved.includes(studio.id)}
            eager={near && i < (view.page + 2) * view.size}
            open={() => openStudio(studio)}
            bookmark={bookmark && (() => bookmark(studio.id))}
          />
        ))}
      </ul>
    </section>
  );
}
