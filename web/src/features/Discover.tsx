import groups, {
  GroupLooks,
  groupFor,
  matchesItem,
  matchesGroup,
} from "../components/FashionGroups";
import { Options, Compare, Editorial } from "./Magazine";
import PhotoExamples from "./PhotoExamples";
import StudioWorks from "./StudioWorks";
import { categoriesOf, worksOf } from "../components/studio";
import { useEffect, useRef, useState as state } from "react";
import {
  Search,
  Bookmark,
  ChevronRight,
  ChevronLeft,
  ArrowRight,
} from "lucide-react";
import { startingPrice } from "../components/ServicePrices";
import { photo } from "../components/fields";
import Category from "../components/Category";
import { api } from "../api";
const normalize = (value: string) => value.toLowerCase().replace(/[.·\s]/g, "");
const slides = [
  [
    "브랜드의 첫인상,",
    "제품 촬영부터 다르게",
    "촬영 의뢰하기",
    14,
    "",
    "스니커즈 제품 촬영",
  ],
  [
    "우리 브랜드와 맞는",
    "스튜디오를 찾아보세요",
    "스튜디오 찾기",
    11,
    "explore",
    "아우터 스트리트 룩북",
  ],
  [
    "샘플 테스트부터",
    "컷별 검수까지 한곳에서",
    "이용방법 보기",
    12,
    "guide",
    "진주 목걸이 제품 촬영",
  ],
] as const;

export default function Discover({
  page,
  studios: members,
  examples = [],
  saved,
  brand,
  run,
  load,
  go,
  dialog,
  request,
  as,
  cats,
  cat,
  filter,
  query,
  search,
}) {
  const [options, setOptions] = state([true, true, true, true, true]);
  const [showExamples, toggleExamples] = state(false);
  const preview = page !== "saved" && examples.length > 0 && (!members.length || showExamples);
  const studios = preview ? examples : members;
  const [slide, move] = state(1),
    [order, sort] = state("추천순"),
    [row, shift] = state(0);
  useEffect(() => {
    if (page) return;
    const timer = window.setTimeout(
      () => move((slide + 1) % slides.length),
      7_000,
    );
    return () => window.clearTimeout(timer);
  }, [page, slide]);

  const activeGroup = groupFor(cat)?.name;
  const s = slides[slide];
  const shutterBusy = useRef(false);

  async function selectCategory(button: HTMLButtonElement, category: string) {
    if (shutterBusy.current) return;
    const iris = button.querySelector(".iris");
    const flash = button.querySelector(".flash");
    if (
      iris &&
      flash &&
      !window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      shutterBusy.current = true;
      const shutter = iris.animate(
        [
          { r: "29px", strokeWidth: 0 },
          { r: "14.5px", strokeWidth: 29, offset: 0.32 },
          { r: "29px", strokeWidth: 0 },
        ],
        250,
      );
      const light = flash.animate(
        [{ opacity: 0 }, { opacity: 1, offset: 0.16 }, { opacity: 0 }],
        { delay: 65, duration: 185, easing: "ease-out" },
      );
      await Promise.allSettled([shutter.finished, light.finished]);
      shutterBusy.current = false;
      if (!button.isConnected) return;
    }
    go("explore");
    filter(category);
  }

  function card(a) {
    const marked = saved.includes(a.id);
    // 분야를 고르면 그 분야의 작업 사진을 보여 준다.
    const works = worksOf(a);
    const start = Math.max(
      0,
      page ? works.findIndex((w) => matchesItem(cat, w.category)) : 0,
    );
    return (
      <article key={a.id}>
        <button
          className="card"
          onClick={() => dialog("detail", { ...a, start })}
        >
          {!page ? (
            <div className="exposure">
              {" "}
              <img loading="lazy" src={works[start].src} alt={a.name + " 대표 촬영"} />
              <span aria-hidden="true">
                ＋<small>F 2.8　 ISO 100　 1/250</small>
              </span>
            </div>
          ) : (
            <img loading="lazy" src={works[start].src} alt={a.name + " 대표 촬영"} />
          )}{" "}
          <h3>{a.name} {a.isFictional && <small className="sampleBadge">가상</small>}
            {a.isQA && <small className="sampleBadge">테스트</small>}</h3>
          <span>
            {[...categoriesOf(a), a.city].filter(Boolean).join(" · ")}
          </span>
          {a.services?.length > 0 && (
            <span className="specialtySummary">
              {a.services.map((r) => r.specialty).join(" · ")}
            </span>
          )}
          <strong>{startingPrice(a)}</strong>
        </button>
        {!a.isFictional && <button
          className="bookmark"
          aria-label={a.name + " 북마크"}
          aria-pressed={marked}
          onClick={() => {
            if (brand)
              return run(async () => {
                await api("bookmark", { id: a.id, saved: !marked });
                await load();
              });
            as("brand");
            dialog("login");
          }}
        >
          <Bookmark
            size={24}
            fill={marked ? "#435f7d" : "#34496222"}
            color="white"
          />
        </button>}
      </article>
    );
  }
  function list() {
    const home = !page;
    let arr = studios.filter(
      (a) =>
        (page != "saved" || saved.includes(a.id)) &&
        matchesGroup(cat, a) &&
        normalize(
          [
            a.name,
            a.city,
            ...categoriesOf(a),
            ...(a.services || []).map((r) => r.specialty),
          ].join(" "),
        ).includes(normalize(query)),
    );
    if (home && !arr.length && !examples.length) return null;
    if (!preview) arr.sort((a,b) => Number(!!a.isQA) - Number(!!b.isQA));
    if (order == "가격 낮은순" && !home) arr.sort((a, b) => a.price - b.price);
    return (
      <section>
        <div className="between">
          <h2>
            {preview ? "스튜디오 체험관" : home
              ? "추천 스튜디오"
              : page == "saved"
                ? "북마크"
                : "스튜디오 찾기"}
          </h2>
          {home ? (
            <div className="row">
              <button className="more" onClick={() => go("explore")}>
                전체보기 <ChevronRight size={16} />
              </button>
              {arr.length > 4 && (
                <>
                  <button
                    className="round"
                    aria-label="이전 추천"
                    onClick={() => shift((row + arr.length - 4) % arr.length)}
                  >
                    <ChevronLeft />
                  </button>
                  <button
                    className="round"
                    aria-label="다음 추천"
                    onClick={() => shift((row + 4) % arr.length)}
                  >
                    <ChevronRight />
                  </button>
                </>
              )}
            </div>
          ) : (
            <select value={order} onChange={(e) => sort(e.target.value)}>
              <option>추천순</option>
              <option>가격 낮은순</option>
            </select>
          )}
        </div>
        {page !== "saved" && examples.length > 0 && (
          <div className="sampleInfo">
            <span>{preview ? "가상 업체와 예시 사진으로 견적을 계산해 보세요. 실제 예약은 접수되지 않습니다." : members.some(a => a.isQA) ? "테스트 스튜디오는 QA 브랜드만 의뢰할 수 있습니다. 체험관에서는 로그인 없이 견적을 계산할 수 있습니다." : "가상 스튜디오에서 견적 계산을 체험할 수 있습니다."}</span>
            {members.length > 0 && <button onClick={() => { toggleExamples(!preview); shift(0); }}>
              {preview ? "입점 업체 보기" : "체험관 보기"}
            </button>}
          </div>
        )}
        {!home && (
          <>
            <label className="search">
              <Search />
              <input
                autoFocus
                value={query}
                placeholder="스튜디오명, 지역, 전문 분야 검색"
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <div className="tabs">
              {groups.map(({ name: c }) => (
                <button
                  className={activeGroup === c ? "active" : ""}
                  key={c}
                  aria-pressed={activeGroup === c}
                  onClick={() => filter(activeGroup === c ? "전체" : c)}
                >
                  {c}
                </button>
              ))}
            </div>
            <GroupLooks selection={cat} select={filter} />
          </>
        )}
        {!home && arr.length > 0 && (
          <p className="hint" aria-live="polite">
            {cat === "전체" ? "" : activeGroup + " 촬영 "}스튜디오 {arr.length}
            곳
          </p>
        )}
        <div className="grid">
          {(home
            ? [...arr.slice(row), ...arr.slice(0, row)].slice(0, 4)
            : arr
          ).map(card)}
        </div>
        {!arr.length && (
          <p className="empty">
            {page == "saved"
              ? "마음에 드는 스튜디오를 북마크해 보세요."
              : query.trim()
                ? "검색 조건과 일치하는 스튜디오가 없습니다."
                : "해당 품목에 등록된 스튜디오가 없습니다."}
          </p>
        )}
      </section>
    );
  }
  function homepage() {
    return (
      <>
        <div
          className={[
            "edition",
            options[0] ? "big" : "",
            options[1] ? "turn" : "",
            options[2] ? "finder" : "",
          ].join(" ")}
        >
          {import.meta.env.DEV && (
            <Options options={options} setOptions={setOptions} />
          )}
          <div key={slide} className={"hero slide" + slide}>
            <img className="heroimg" src={photo(s[3])} alt={s[5]} />
            <div className="copy">
              <small>
                PPADEON　 /　 {["PRODUCT", "LOOKBOOK", "DETAIL"][slide]}　 —　 0
                {((slide + 2) % 3) + 1}
              </small>
              {options[0] ? (
                <>
                  <h1>
                    {["In", "Street", "Fine"][slide]}{" "}
                    <em>{["Motion", "Focus", "Details"][slide]}</em>
                  </h1>
                  <p>
                    {s[0]} {s[1]}
                  </p>
                </>
              ) : (
                <>
                  <h1>
                    {s[0]}
                    <br />
                    {s[1]}
                  </h1>
                </>
              )}
              <button onClick={() => (slide ? go(String(s[4])) : request())}>
                {s[2]}
                <ArrowRight size={18} />
              </button>
            </div>
            <div className="progressLine" />
            <div className="slider">
              <button
                aria-label="이전 배너"
                onClick={() =>
                  move((slide + slides.length - 1) % slides.length)
                }
              >
                <ChevronLeft size={17} />
              </button>
              {options[0] ? ((slide + 2) % 3) + 1 : slide + 1}{" "}
              <span>/ {slides.length}</span>
              <button
                aria-label="다음 배너"
                onClick={() => move((slide + 1) % slides.length)}
              >
                <ChevronRight size={17} />
              </button>
            </div>
          </div>
          <div className="shortcuts">
            {groups.map(({ name: c, icon }) => (
              <button
                key={c}
                onClick={(event) => selectCategory(event.currentTarget, c)}
              >
                <span className="optic">
                  <Category name={icon} />
                </span>
                {c}
              </button>
            ))}
          </div>
          {studios.length > 0 && list()}
          {options[3] && <Compare />}
          {options[4] && <Editorial go={go} />}
          {studios.length ? (
            <StudioWorks
              studios={studios}
              cats={cats}
              openStudio={(a, start) => dialog("detail", { ...a, start })}
            />
          ) : (
            <PhotoExamples />
          )}
          {members.length <= 4 && (
            <section className="panel">
              <h3>스튜디오로 참여하기</h3>
              <p>
                대표 사진과 촬영 분야를 등록하고 브랜드의 견적 요청을
                받아보세요.
              </p>
              <button
                className="soft"
                onClick={() => {
                  as("studio");
                  dialog("join");
                }}
              >
                스튜디오 회원가입
              </button>
            </section>
          )}
        </div>
      </>
    );
  }
  return page ? (
    <>
      {list()}
      {page === "explore" &&
        !query.trim() &&
        !studios.some((a) => matchesGroup(cat, a)) && (
          <PhotoExamples key={cat} category={cat} />
        )}
    </>
  ) : (
    homepage()
  );
}
