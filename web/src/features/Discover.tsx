import groups, {
  GroupLooks,
  groupFor,
  matchesItem,
  matchesGroup,
} from "../components/FashionGroups";
import { Options, Compare, Editorial } from "./Magazine";
import { categoriesOf, worksOf } from "../components/studio";
import { useEffect, useRef, useState as state } from "react";
import {
  Search,
  Bookmark,
  ChevronRight,
  ChevronLeft,
  ArrowRight,
  Tag,
} from "lucide-react";
import { photo } from "../components/fields";
import Category from "../components/Category";
const normalize = (value: string) => value.toLowerCase().replace(/[.·#\s]/g, "");
const slides = [
  [
    "브랜드의 첫인상,",
    "제품 촬영부터 다르게",
    "촬영 의뢰하기",
    "A07_05_campaign",
    "",
    "스니커즈 제품 촬영",
  ],
  [
    "우리 브랜드와 맞는",
    "스튜디오를 찾아보세요",
    "스튜디오 보기",
    "M05_05_campaign",
    "explore",
    "행거에 걸린 재킷 촬영",
  ],
  [
    "샘플 테스트부터",
    "컷별 검수까지 한곳에서",
    "이용방법 보기",
    "A03_05_campaign",
    "guide",
    "캔버스 토트백 제품 촬영",
  ],
] as const;

export default function Discover({
  page,
  studioViewer,
  studios,
  saved,
  bookmark,
  openStudio,
  go,
  dialog,
  request,
  as,
  cat,
  filter,
  query,
  search,
}) {
  const [options, setOptions] = state([true, true, true, true, true]);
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
  const headline = studioViewer && slide === 0
    ? ["새 의뢰부터 최종 납품까지", "작업 관리에서 확인하세요"]
    : studioViewer && slide === 1
      ? ["다양한 스튜디오의", "촬영 포트폴리오를 둘러보세요"]
      : s;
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
        <button className="card" onClick={() => openStudio(a, start)}>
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
          <h3>{a.name}{" "}
            {a.isQA && <small className="sampleBadge">테스트 {a.portfolioCode}</small>}</h3>
          <p>{a.bio}</p>
        </button>
        {a.services?.length > 0 && (
          <button
            className="productCount"
            aria-label={`${a.name} 상품 ${a.services.length}개 보기`}
            onClick={() => openStudio(a, 0, "products")}
          >
            <Tag size={14} />
            상품 <b>{a.services.length}</b>
          </button>
        )}
        {!studioViewer && (
          <button
            className="bookmark"
            aria-label={a.name + " 북마크"}
            aria-pressed={marked}
            onClick={() => bookmark(a.id)}
          >
            <Bookmark
              size={24}
              fill={marked ? "#435f7d" : "#34496222"}
              color="white"
            />
          </button>
        )}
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
            a.portfolioCode,
            ...(a.workNotes || []),
            a.city,
            ...categoriesOf(a),
            a.bio,
            ...(a.services || []).flatMap((r) => [
              r.specialty,
              ...(r.tags || []),
            ]),
          ].join(" "),
        ).includes(normalize(query)),
    );
    if (home && !arr.length) return null;
    arr.sort((a, b) => Number(!!a.isQA) - Number(!!b.isQA));
    if (order == "가격 낮은순" && !home) arr.sort((a, b) => a.price - b.price);
    return (
      <section>
        <div className="between">
          <h2>
            {home
              ? "추천 스튜디오"
              : page == "saved"
                ? "북마크"
                : "스튜디오"}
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
        {!home && (
          <>
            <label className="search">
              <Search />
              <input
                autoFocus
                value={query}
                placeholder="스튜디오명, 지역, 상품명, 폴더 코드 검색"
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
                    {headline[0]} {headline[1]}
                  </p>
                </>
              ) : (
                <>
                  <h1>
                    {headline[0]}
                    <br />
                    {headline[1]}
                  </h1>
                </>
              )}
              <button onClick={() => {
                if (slide) go(s[4]);
                else if (studioViewer) go("studio");
                else request();
              }}>
                {!slide && studioViewer ? "작업 관리로 이동" : s[2]}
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
          {options[4] && <Editorial />}
          {!studioViewer && studios.length <= 4 && (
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
  return page ? list() : homepage();
}
