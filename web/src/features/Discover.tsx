import PhotoExamples from "./PhotoExamples";
import { useState as state } from "react";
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
  ["브랜드의 첫인상,", "제품 촬영부터 다르게", "촬영 의뢰하기", 14, ""],
  [
    "우리 브랜드와 맞는",
    "스튜디오를 찾아보세요",
    "스튜디오 찾기",
    16,
    "explore",
  ],
  ["샘플 테스트부터", "컷별 검수까지 한곳에서", "이용방법 보기", 2, "guide"],
];

export default function Discover({
  page,
  studios,
  saved,
  save,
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
  const [slide, move] = state(0),
    [order, sort] = state("추천순"),
    [row, shift] = state(0);
  const s = slides[slide],
    key = "saved0";
  function card(a) {
    const marked = saved.includes(a.id);
    return (
      <article key={a.id}>
        <button className="card" onClick={() => dialog("detail", a)}>
          <img src={a.cover} alt={a.name + " 대표 촬영"} />
          <h3>{a.name}</h3>
          <span>{[a.category, a.city].filter(Boolean).join(" · ")}</span>
          {a.services?.length > 0 && (
            <span className="specialtySummary">
              {a.services.map((r) => r.specialty).join(" · ")}
            </span>
          )}
          <strong>{startingPrice(a)}</strong>
        </button>
        <button
          className="bookmark"
          aria-label={a.name + " 북마크"}
          aria-pressed={marked}
          onClick={() => {
            const next = marked
              ? saved.filter((i) => i != a.id)
              : [...saved, a.id];
            if (brand)
              return run(async () => {
                await api("bookmark", { id: a.id, saved: !marked });
                await load();
              });
            save(next);
            localStorage.setItem(key, JSON.stringify(next));
          }}
        >
          <Bookmark
            size={24}
            fill={marked ? "#3366ff" : "#0002"}
            color="white"
          />
        </button>
      </article>
    );
  }
  function list() {
    const home = !page;
    let arr = studios.filter(
      (a) =>
        (page != "saved" || saved.includes(a.id)) &&
        (cat == "전체" || a.category == cat) &&
        normalize(
          [
            a.name,
            a.city,
            a.category,
            ...(a.services || []).map((r) => r.specialty),
          ].join(" "),
        ).includes(normalize(query)),
    );
    if (order == "가격 낮은순" && !home) arr.sort((a, b) => a.price - b.price);
    return (
      <section>
        <div className="between">
          <h2>
            {home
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
              {cats.map((c) => (
                <button
                  className={cat == c ? "active" : ""}
                  key={c}
                  onClick={() => filter(c)}
                >
                  {c}
                </button>
              ))}
            </div>
          </>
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
                : "아직 공개된 스튜디오가 없습니다."}
          </p>
        )}
      </section>
    );
  }
  function homepage() {
    return (
      <>
        <div className={"hero slide" + slide}>
          <img
            className="heroimg"
            src={photo(s[3])}
            alt="제품 촬영 포트폴리오"
          />
          <div className="copy">
            <small>PPADEON STUDIO</small>
            <h1>
              {s[0]}
              <br />
              {s[1]}
            </h1>
            <button onClick={() => (slide ? go(String(s[4])) : request())}>
              {s[2]}
              <ArrowRight size={18} />
            </button>
          </div>
          <div className="slider">
            <button
              aria-label="이전 배너"
              onClick={() => move((slide + 2) % 3)}
            >
              <ChevronLeft size={17} />
            </button>
            {slide + 1} <span>/ 3</span>
            <button
              aria-label="다음 배너"
              onClick={() => move((slide + 1) % 3)}
            >
              <ChevronRight size={17} />
            </button>
          </div>
        </div>
        <div className="shortcuts">
          {cats.map((c, i) => (
            <button
              key={c}
              onClick={() => {
                go("explore");
                filter(c);
              }}
            >
              <Category i={i} />
              {i ? c : "전체보기"}
            </button>
          ))}
        </div>
        {studios.length > 0 && list()}
        {studios.length <= 4 && <PhotoExamples />}
        {studios.length > 4 ? (
          <section>
            <h2>촬영 포트폴리오</h2>
            <div className="grid">
              {studios.slice(4, 8).map((a) => (
                <button
                  className="folio"
                  key={a.id}
                  onClick={() => dialog("detail", a)}
                >
                  <img src={a.cover} />
                  <b>
                    {a.category} 촬영 · {a.name}
                  </b>
                </button>
              ))}
            </div>
          </section>
        ) : (
          <section className="panel">
            <h3>스튜디오로 참여하기</h3>
            <p>
              대표 사진과 촬영 분야를 등록하고 브랜드의 견적 요청을 받아보세요.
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
      </>
    );
  }
  return page ? (
    <>
      {list()}
      {page === "explore" &&
        !query.trim() &&
        !studios.some((a) => cat === "전체" || cat === a.category) && (
          <PhotoExamples key={cat} category={cat} />
        )}
    </>
  ) : (
    homepage()
  );
}
