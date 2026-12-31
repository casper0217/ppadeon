import groups, {
  GroupLooks,
  groupFor,
  matchesItem,
  matchesGroup,
} from "../components/FashionGroups";
import { Options, Compare } from "./Magazine";
import NewStudiosSection from "./NewStudiosSection";
import HashtagPicker from "../components/HashtagPicker";
import { choices, recommend } from "../components/hashtags";
import SectionNavigation from "../components/SectionNavigation";
import {
  CUTS,
  categoriesOf,
  cutIn,
  heldCuts,
  worksOf,
  type Work,
} from "../components/studio";
import { useEffect, useRef, useState as state } from "react";
import {
  Search,
  Bookmark,
  ChevronRight,
  ChevronLeft,
  ArrowRight,
  Tag,
} from "lucide-react";
import { readDraft, writeDraft } from "../components/tabDraft";
import { earliestShoot } from "../components/schedule";
import { api } from "../api";
import { photo, won } from "../components/fields";
import Category from "../components/Category";
import { RequestChoices } from "./ShootBoard";
const normalize = (value: string) =>
  value.toLowerCase().replace(/[.·#\s]/g, "");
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
    "테스트 촬영부터",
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
  activity,
  viewer,
  studios,
  saved,
  bookmark,
  openStudio,
  go,
  dialog,
  request,
  publishPost,
  as,
  cat,
  filter,
  query,
  search,
  cut,
  pickCut,
  onlyNew,
  showOnlyNew,
}) {
  const [options, setOptions] = state([true, true, true, true, true]);
  const [area, region] = state("");
  const [kind, type] = state("");
  const [fee, maxPrice] = state("");
  const [min, minimum] = state("");
  const [day, when] = state("");
  const [limit, more] = state(16);
  const [posts, update] = state<any[]>([]);
  const key = "compare:" + (viewer?.id || 0);
  const [compared, mark] = state<number[]>(() => readDraft(key) || []);
  const picked = studios.filter((s) => compared.includes(s.id));
  // 고른 해시태그는 이 탭에서 메인페이지와 스튜디오 찾기가 함께 쓴다.
  const tagKey = "tags:" + (viewer?.id || 0);
  const [wish, setWish] = state<string[]>(() => readDraft(tagKey) || []);
  const tagChoices = studioViewer ? [] : choices(studios);
  const pickedTags = wish.filter((tag) => tagChoices.includes(tag));
  const pickTags = (values: string[]) => {
    setWish(values);
    writeDraft(tagKey, values);
    shift(0);
  };
  const recent = (readDraft("recent:" + (viewer?.id || 0)) || [])
    .map((id) => studios.find((s) => s.id === id))
    .filter(Boolean);
  // 북마크를 누르는 동안 추천 순서가 바뀌지 않도록, 화면을 열었을 때의 취향을 계속 쓴다.
  const liked = useRef({ key: "", clicked: false, list: [] as any[] });
  const likedKey = page + ":" + (viewer?.id || 0);
  if (liked.current.key !== likedKey || !liked.current.clicked)
    liked.current = {
      key: likedKey,
      clicked: false,
      list: studios.flatMap((studio) => {
        const weight =
          (saved.includes(studio.id) ? 1 : 0) +
          (recent.includes(studio) ? 0.5 : 0);
        return weight ? [{ studio, weight }] : [];
      }),
    };
  const newcomers = studios
    .filter((s) => s.isNewStudio)
    .sort((a, b) => a.newStudioOrder - b.newStudioOrder);
  const creators = studios
    .filter((s) => s.memberType === "freelancer")
    .slice(0, 4);
  const boards =
    viewer?.role === "brand"
      ? activity.pending
      : studioViewer
        ? activity.open
        : posts;
  const changeList = (values: number[]) => {
    mark(values);
    writeDraft(key, values);
  };
  const priceText = (a) =>
    a.price
      ? (a.services?.find((s) => s.price === a.price)?.unit || "컷") +
        "당 " +
        won(a.price) +
        "부터"
      : "가격 협의";
  const firstDay = (a) =>
    [earliestShoot(a), a.freelance?.available || ""].sort()[1];
  useEffect(() => {
    if (page || viewer) return;
    let done = false;
    api("board")
      .then((data) => {
        if (!done) update(data.items);
      })
      .catch(() => {});
    return () => {
      done = true;
    };
  }, [page, viewer?.id]);

  const [related, showRelated] = state(false);
  const [slide, move] = state(1),
    [order, sort] = state("추천순"),
    [row, shift] = state(0);
  useEffect(
    () => more(16),
    [area, kind, fee, min, day, query, cat, cut, order, page],
  );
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
  const headline =
    studioViewer && slide === 0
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

  function card(a, photo = -1, reasons: string[] = []) {
    const marked = saved.includes(a.id);
    // 분야를 고르면 그 분야의 작업 사진을 보여 준다.
    const works = worksOf(a);
    const start =
      photo >= 0
        ? photo
        : Math.max(
            0,
            page ? works.findIndex((w) => matchesItem(cat, w.category)) : 0,
          );
    return (
      <article key={a.id + ":" + works[start].src}>
        <button
          className="card"
          onClick={() => openStudio(a, start, photo < 0 ? "" : "works")}
        >
          {!page ? (
            <div className="exposure">
              {" "}
              <img
                loading="lazy"
                src={works[start].src}
                alt={a.name + " 대표 촬영"}
              />
              <span aria-hidden="true">
                ＋<small>F 2.8　 ISO 100　 1/250</small>
              </span>
            </div>
          ) : (
            <img
              loading="lazy"
              src={works[start].src}
              alt={a.name + " 대표 촬영"}
            />
          )}{" "}
          <h3>
            {a.name}{" "}
            {a.memberType === "freelancer" && (
              <small className="sampleBadge">프리랜서</small>
            )}
            {a.isQA && (
              <small className="sampleBadge">테스트 {a.portfolioCode}</small>
            )}
          </h3>
          <div className="priceLocation">
            {a.city && <small>{a.city}</small>} <b>{priceText(a)}</b>
          </div>
          <p>{photo < 0 ? a.bio : works[start].note}</p>
          {reasons.length > 0 && (
            <p className="cardTags">
              {reasons.map((tag) => "#" + tag).join(" ")}
            </p>
          )}
          {page && (
            <p className="cutChips">
              {photo < 0 ? (
                heldCuts(a).map((c) => <span key={c.name}>{c.name}</span>)
              ) : (
                <>
                  <span>{works[start].cut}</span>
                  {works[start].tags.map((tag) => (
                    <i key={tag}>#{tag}</i>
                  ))}
                </>
              )}
            </p>
          )}
        </button>
        {!!page && !studioViewer && (
          <button
            type="button"
            className="compareToggle"
            aria-label={a.name + " 비교"}
            aria-pressed={compared.includes(a.id)}
            disabled={picked.length >= 3 && !compared.includes(a.id)}
            onClick={() =>
              changeList(
                compared.includes(a.id)
                  ? compared.filter((id) => id !== a.id)
                  : [...picked.map((s) => s.id), a.id],
              )
            }
          >
            {compared.includes(a.id) ? "✓ 비교 중" : "+ 비교"}
          </button>
        )}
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
            onClick={() => {
              liked.current.clicked = true;
              bookmark(a.id);
            }}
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
    const shown = studios.filter(
      (a) =>
        (page != "saved" || saved.includes(a.id)) &&
        (home ||
          ((!onlyNew || a.isNewStudio) &&
            matchesGroup(cat, a) &&
            (!area || a.city?.startsWith(area)) &&
            (!kind ||
              (kind === "freelance") === (a.memberType === "freelancer")) &&
            (!min || a.price >= Number(min)) &&
            (!fee || (a.price && a.price <= Number(fee))) &&
            (!day || firstDay(a) <= day))),
    );
    // 컷 종류는 버튼으로 고르거나 검색어에 적을 수 있다.
    const [named, words] = home ? ["", ""] : cutIn(normalize(query));
    const wanted = home ? "" : named || cut;
    const photosWhere = (a, match: (work: Work) => boolean) =>
      worksOf(a).flatMap((work, index) =>
        matchesItem(cat, work.category) && match(work)
          ? [{ studio: a, index }]
          : [],
      );
    let arr = shown.filter((a) =>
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
      ).includes(words),
    );
    if (home && !arr.length) return null;
    // 해시태그를 골랐으면 맞는 곳만, 메인페이지에서는 저장하고 본 곳과 비슷한 순서로 보여 준다.
    const tagRanked =
      studioViewer || page === "saved" || (!home && !pickedTags.length)
        ? null
        : recommend<any>(arr, pickedTags, liked.current.list);
    const reasons = new Map(tagRanked?.map((r) => [r.studio.id, r.tags]));
    if (tagRanked) arr = tagRanked.map((r) => r.studio);
    arr.sort((a, b) => Number(!!a.isQA) - Number(!!b.isQA));
    if (!home && onlyNew && order === "추천순")
      arr.sort((a, b) => a.newStudioOrder - b.newStudioOrder);
    if (!home && order === "북마크 많은순")
      arr.sort((a, b) => b.savedCount - a.savedCount);
    if (!home && order === "신규 등록순")
      arr.sort((a, b) => (b.joined || 0) - (a.joined || 0) || b.id - a.id);
    if (order == "가격 낮은순" && !home)
      arr.sort((a, b) => (a.price ?? Infinity) - (b.price ?? Infinity));
    // 컷 종류를 고르면 대표 컷이 같은 사진만 보여 준다. 보조 태그는 따로 펼쳐 본다.
    const photos = wanted
      ? arr.flatMap((a) => photosWhere(a, (w) => w.cut === wanted))
      : [];
    const tagged = wanted
      ? arr.flatMap((a) => photosWhere(a, (w) => w.tags.includes(wanted)))
      : [];
    return (
      <section className={home ? undefined : "studioSearch"}>
        <div className="between">
          <h2>
            {home
              ? "추천 스튜디오"
              : page == "saved"
                ? "북마크"
                : onlyNew
                  ? "신규 입점 스튜디오"
                  : "스튜디오"}
          </h2>
          {home ? (
            <SectionNavigation
              label="전체보기"
              target="추천"
              more={() => go("explore")}
              move={
                arr.length > 4
                  ? (direction) =>
                      shift((row + arr.length + direction * 4) % arr.length)
                  : undefined
              }
            />
          ) : (
            <select
              aria-label="스튜디오 정렬"
              value={order}
              onChange={(e) => sort(e.target.value)}
            >
              <option>추천순</option>
              <option>가격 낮은순</option>
              <option>북마크 많은순</option>
              <option>신규 등록순</option>
            </select>
          )}
        </div>
        {home && (
          <>
            <HashtagPicker
              tags={tagChoices}
              picked={pickedTags}
              pick={pickTags}
            />
            {tagRanked && (
              <p className="hashtagNote" aria-live="polite">
                {pickedTags.length
                  ? `고른 해시태그에 맞는 스튜디오 ${arr.length}곳이에요.`
                  : "저장하거나 본 스튜디오와 해시태그나 분야가 비슷한 곳이에요."}
                {pickedTags.length > 0 && (
                  <button onClick={() => pickTags([])}>선택 해제</button>
                )}
              </p>
            )}
          </>
        )}
        {!home && (
          <>
            <label className="search">
              <Search />
              <input
                aria-label="스튜디오 검색"
                autoFocus={
                  window.matchMedia("(hover: hover) and (pointer: fine)")
                    .matches
                }
                enterKeyHint="search"
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.nativeEvent.isComposing)
                    e.currentTarget.blur();
                }}
                value={query}
                placeholder="스튜디오명, 지역, 상품명, 컷 종류 검색"
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <details className="searchOptions">
              <summary>
                지역 · 단가 · 일정 · 작업자 유형{" "}
                {[area, kind, min, fee, day].filter(Boolean).length || ""}
              </summary>
              <div className="flowTools">
                <select
                  aria-label="지역"
                  value={area}
                  onChange={(e) => region(e.target.value)}
                >
                  <option value="">전국</option>
                  {Array.from(
                    new Set<string>(
                      studios.map((s) => s.city?.split(" ")[0]).filter(Boolean),
                    ),
                  )
                    .sort()
                    .map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                </select>
                <select
                  aria-label="작업자 유형"
                  value={kind}
                  onChange={(e) => type(e.target.value)}
                >
                  <option value="">전체 작업자</option>
                  <option value="studio">스튜디오</option>
                  <option value="freelance">프리랜서</option>
                </select>
                <input
                  inputMode="numeric"
                  aria-label="최저 단가"
                  maxLength={9}
                  placeholder="최저 단가 (원)"
                  value={min}
                  onChange={(e) => minimum(e.target.value.replace(/\D/g, ""))}
                />
                <input
                  inputMode="numeric"
                  aria-label="최고 단가"
                  maxLength={9}
                  placeholder="최고 단가 (원)"
                  value={fee}
                  onChange={(e) => maxPrice(e.target.value.replace(/\D/g, ""))}
                />
                <label>
                  테스트 희망일{" "}
                  <input
                    type="date"
                    value={day}
                    onChange={(e) => when(e.target.value)}
                  />
                </label>
              </div>
              {fee && Number(min) > Number(fee) && (
                <p role="alert" className="warn">
                  최고 단가를 최저 단가 이상으로 입력하세요.
                </p>
              )}
              <p>
                일정은 준비 기간과 작업 시작일로 추정해요. 실제 예약은 견적에서
                확인해 주세요.
              </p>
            </details>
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
            <div className="cutTabs" role="group" aria-label="컷 종류">
              {CUTS.map((name) => (
                <button
                  key={name}
                  aria-pressed={wanted === name}
                  onClick={() => {
                    if (named) search("");
                    showRelated(false);
                    pickCut(wanted === name ? "" : name);
                  }}
                >
                  {name}{" "}
                  <small>
                    {arr.reduce(
                      (n, a) =>
                        n + photosWhere(a, (w) => w.cut === name).length,
                      0,
                    )}
                  </small>
                </button>
              ))}
            </div>
            {page !== "saved" && (
              <HashtagPicker
                tags={tagChoices}
                picked={pickedTags}
                pick={pickTags}
              />
            )}
          </>
        )}
        {!home && arr.length > 0 && (
          <p className="hint" aria-live="polite">
            {cat === "전체" ? "" : activeGroup + " 촬영 "}
            {wanted
              ? `${wanted} 사진 ${photos.length}장 · 스튜디오 ${
                  new Set(photos.map((p) => p.studio.id)).size
                }곳`
              : `스튜디오 ${arr.length}곳`}
          </p>
        )}
        {!home &&
          !!(
            onlyNew ||
            (page !== "saved" && pickedTags.length) ||
            area ||
            min ||
            fee ||
            day ||
            kind ||
            query ||
            wanted ||
            cat !== "전체" ||
            order !== "추천순"
          ) && (
            <button
              className="compareToggle"
              onClick={() => {
                showOnlyNew(false);
                pickTags([]);
                region("");
                type("");
                maxPrice("");
                minimum("");
                when("");
                search("");
                pickCut("");
                filter("전체");
                sort("추천순");
              }}
            >
              모든 필터 초기화
            </button>
          )}
        {!home && !!picked.length && (
          <section className="compareStrip">
            <div className="between">
              <b>촬영팀 비교 {picked.length} / 3</b>
              <button onClick={() => changeList([])}>비교 해제</button>
            </div>
            <div>
              {picked.map((s) => (
                <button key={s.id} onClick={() => openStudio(s)}>
                  <img src={s.cover} alt="" />
                  <b>{s.name}</b>
                  <span>{s.city}</span>
                  <strong>{priceText(s)}</strong>
                  <span>예상 테스트 {firstDay(s)}</span>
                  <small>
                    {s.services?.map((o) => o.specialty).join(" · ")}
                  </small>
                </button>
              ))}
            </div>
          </section>
        )}
        {wanted ? (
          <>
            <div className="grid cutGrid">
              {photos.slice(0, limit).map((p) => card(p.studio, p.index))}
            </div>
            {tagged.length > 0 && (
              <button
                className="soft relatedCuts"
                aria-expanded={related}
                onClick={() => showRelated(!related)}
              >
                #{wanted} 태그가 붙은 다른 컷 {tagged.length}장{" "}
                {related ? "접기" : "보기"}
              </button>
            )}
            {related && (
              <div className="grid cutGrid relatedGrid">
                {tagged.map((p) => card(p.studio, p.index))}
              </div>
            )}
          </>
        ) : (
          <div className="grid">
            {(home
              ? [...arr.slice(row), ...arr.slice(0, row)].slice(0, 4)
              : arr.slice(0, limit)
            ).map((a) => card(a, -1, reasons.get(a.id)))}
          </div>
        )}
        {!home && (wanted ? photos : arr).length > limit && (
          <button
            className="moreResults soft"
            onClick={() => more((n) => n + 16)}
          >
            더 보기 · {(wanted ? photos : arr).length - limit}개 남음
          </button>
        )}
        {arr.length > 0 && wanted && !photos.length && (
          <p className="empty">확인된 {wanted} 사진이 아직 없습니다.</p>
        )}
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
              <button
                onClick={() => {
                  if (slide) go(s[4]);
                  else if (studioViewer) go("studio");
                  else request();
                }}
              >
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
          {!studioViewer && (
            <RequestChoices find={() => go("explore")} post={publishPost} />
          )}
          {studios.length > 0 && list()}
          {boards.length > 0 && (
            <section className="homeBriefs">
              <div className="between">
                <h2>
                  {viewer?.role === "brand" ? "내 공개프로젝트" : "최근 공개프로젝트"}
                </h2>
                <button className="more" onClick={() => go("board")}>
                  전체보기 <ChevronRight size={16} />
                </button>
              </div>
              {boards.slice(0, 3).map((x) => (
                <button
                  className="briefLink"
                  key={x.id}
                  onClick={() => go("board", x.id)}
                >
                  <span>
                    {x.title} · {x.kind}
                  </span>
                  <small>
                    {x.status === "모집 중" ? x.deadline + " 마감" : x.status}
                  </small>
                  <b>{won(x.budget)}</b>
                </button>
              ))}
            </section>
          )}
          {[
            [creators, "프리랜서 만나기"],
            [recent, "최근 본 촬영팀"],
          ].map(
            ([rows, label]: any) =>
              rows.length > 0 && (
                <section className="recentStudios" key={label}>
                  <h2>{label}</h2>
                  <div>
                    {rows.map((s) => (
                      <button key={s.id} onClick={() => openStudio(s)}>
                        <img src={s.cover} alt="" loading="lazy" />
                        <strong>{s.name}</strong>
                        <span>{priceText(s)}</span>
                      </button>
                    ))}
                  </div>
                </section>
              ),
          )}
          {options[3] && <Compare />}
          {options[4] && (
            <NewStudiosSection
              studios={newcomers}
              saved={saved}
              openStudio={openStudio}
              bookmark={studioViewer ? undefined : bookmark}
              more={() => go("explore", 0, "", true)}
            />
          )}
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
