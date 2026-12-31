import { Professional } from "./Freelance";
import { testCopy } from "../components/fields";
import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Bookmark,
  Calculator,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  MapPin,
  X,
} from "lucide-react";
import { startingPrice } from "../components/ServicePrices";
import StudioRecommendationCard from "../components/StudioRecommendationCard";
import { won } from "../components/fields";
import {
  captionOf,
  categoriesOf,
  heldCuts,
  similarStudios,
  worksFor,
  worksOf,
} from "../components/studio";
import Estimate, { firstQuote, priceOf, withProduct } from "./Estimate";
import Gallery from "./Gallery";
import OrderForm from "./OrderForm";
import Products from "./Products";
import QuoteBuilder from "./QuoteBuilder";
import Questions from "./Questions";

const TABS = [
  ["products", "상품"],
  ["works", "컷 예시"],
  ["price", "가격·작업 방식"],
  ["reviews", "촬영 후기"],
  ["questions", "문의"],
];
const PRODUCT_TABS = [...TABS.slice(1), ["products", "다른 상품"]];
const STANDARD_PROCESS = [
  "브랜드가 제품과 필요한 컷, 희망 일정을 적어 의뢰합니다.",
  "스튜디오가 항목별 비용과 일정을 담은 견적을 보냅니다.",
  "견적을 확정하면 제품을 스튜디오로 보냅니다.",
  "테스트 컷으로 조명과 구도를 확인하고 승인합니다.",
  "테스트 촬영 승인 후 본 촬영일과 납기를 확정하고 촬영·보정을 진행합니다.",
  "컷별로 검수하고 최종 사진을 내려받습니다.",
];

function Lines({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <div>
      <h3>{title}</h3>
      <ul>
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function Recommended({ studios, saved, open, bookmark }) {
  if (!studios.length) return null;
  return (
    <section className="recommend" aria-labelledby="recommend-title">
      <h2 id="recommend-title">함께 보면 좋은 스튜디오</h2>
      <ul>
        {studios.map((s) => (
          <StudioRecommendationCard
            key={s.id}
            studio={s}
            saved={saved.includes(s.id)}
            open={() => open(s)}
            bookmark={bookmark && (() => bookmark(s.id))}
          />
        ))}
      </ul>
    </section>
  );
}

function Works({ studio, start, product }) {
  const viewer = useRef<HTMLDialogElement>(null);
  const first = useRef<HTMLLIElement>(null);
  const works = product ? worksFor(studio, product) : worksOf(studio);
  const [index, pick] = useState(0);
  const [kind, filter] = useState("전체");
  const kinds = [...new Set(works.map((w) => w.category))].filter(Boolean);
  const [cut, pickCut] = useState("");
  const inKind = works.filter((w) => kind === "전체" || w.category === kind);
  const cuts = product ? [] : heldCuts(studio).map((c) => c.name);
  const visible = inKind.filter((w) => !cut || w.cut === cut);
  const current = visible[index] || visible[0];
  const step = (amount: number) =>
    pick((i) => (i + visible.length + amount) % visible.length);
  // 촬영 예시에서 고른 사진이 있으면 그 사진부터 보여 준다.
  useEffect(() => {
    if (start > 0) first.current?.scrollIntoView({ block: "center" });
  }, []);
  return (
    <>
      {studio.detail && (
        <section>
          <h2>촬영 방식</h2>
          <p className="studioBio">{studio.detail}</p>
        </section>
      )}
      <section>
        <h2>{product ? product + " 예시" : "컷 예시"}</h2>
        {!works.length && (
          <p className="empty">아직 등록된 {product} 예시가 없습니다.</p>
        )}
        {kinds.length > 1 && (
          <div className="tabs" role="group" aria-label="사진 분류">
            {["전체", ...kinds].map((k) => (
              <button
                key={k}
                className={kind === k ? "active" : ""}
                aria-pressed={kind === k}
                onClick={() => {
                  filter(k);
                  pick(0);
                }}
              >
                {k}
              </button>
            ))}
          </div>
        )}
        {cuts.length > 1 && (
          <div className="cutTabs" role="group" aria-label="컷 종류">
            {["", ...cuts].map((c) => (
              <button
                key={c}
                aria-pressed={cut === c}
                onClick={() => {
                  pickCut(c);
                  pick(0);
                }}
              >
                {c || "모든 컷"}{" "}
                <small>{inKind.filter((w) => !c || w.cut === c).length}</small>
              </button>
            ))}
          </div>
        )}
        {works.length > 0 && !visible.length && (
          <p className="empty">확인된 {cut} 사진이 아직 없습니다.</p>
        )}
        <ul className="cutList">
          {visible.map((work, i) => (
            <li
              key={work.src}
              ref={work.src === works[start]?.src ? first : undefined}
            >
              <button
                aria-label={"작업 사진 " + (i + 1) + " 크게 보기"}
                onClick={() => {
                  pick(i);
                  viewer.current?.showModal();
                }}
              >
                <img
                  src={work.src}
                  alt={studio.name + " " + captionOf(work)}
                  loading={i ? "lazy" : "eager"}
                />
              </button>
              <span>{captionOf(work)}</span>
              {work.tags.length > 0 && (
                <small>{work.tags.map((tag) => "#" + tag).join(" ")}</small>
              )}
            </li>
          ))}
        </ul>
      </section>
      {current && (
        <dialog
          ref={viewer}
          className="studioViewer"
          aria-label="작업 사진 확대"
          onClick={(e) => {
            if (e.target === viewer.current) viewer.current.close();
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") step(1);
            if (e.key === "ArrowLeft") step(-1);
          }}
        >
          <div className="between">
            <strong>{captionOf(current)}</strong>
            <button aria-label="닫기" onClick={() => viewer.current?.close()}>
              <X />
            </button>
          </div>
          <img src={current.src} alt={studio.name + " " + captionOf(current)} />
          <div className="between">
            <button aria-label="이전 사진" onClick={() => step(-1)}>
              <ChevronLeft />
            </button>
            <span aria-live="polite">
              {index + 1} / {visible.length}
            </span>
            <button aria-label="다음 사진" onClick={() => step(1)}>
              <ChevronRight />
            </button>
          </div>
        </dialog>
      )}
    </>
  );
}

function PriceAndProcess({ studio }) {
  const tiers = studio.discounts || [];
  const facts = [
    ["작업 기간", studio.leadDays && `제품 도착 후 약 ${studio.leadDays}일`],
    [
      "작업 순서",
      studio.prepDays != null &&
        `준비 ${studio.prepDays}일 · 테스트 ${studio.testDays}일 · 보정 ${studio.editDays}일`,
    ],
    [
      "무료 수정",
      studio.revisions != null &&
        (studio.revisions ? `${studio.revisions}회` : "견적에서 협의"),
    ],
    ["최소 의뢰", studio.minCuts && `${studio.minCuts}컷부터`],
  ].filter(([, value]) => value);
  const notes = [
    ["기본 포함", studio.includes],
    ["별도 비용", studio.extras],
    ["제품 보내기 전", studio.prep],
  ].filter(([, items]) => items?.length);
  return (
    <>
      <section>
        <h2>가격</h2>
        {!studio.services?.length && (
          <p className="hint">아직 공개된 상품이 없습니다.</p>
        )}
        {studio.services?.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>컷 상품</th>
                <th>1 SKU 최대 컷 수</th>
                <th>컷당 가격</th>
              </tr>
            </thead>
            <tbody>
              {studio.services.map((r) => (
                <tr key={r.specialty}>
                  <td>{r.specialty}</td>
                  <td>{r.maxCuts || 5}컷</td>
                  <td>
                    {won(r.price)} / 1{r.unit}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section>
        <h2>수량 할인</h2>
        {tiers.length > 0 ? (
          <table>
            <thead>
              <tr>
                <th>한 번에 의뢰하는 컷 수</th>
                <th>할인</th>
              </tr>
            </thead>
            <tbody>
              {tiers.map((t, i) => (
                <tr key={t.min}>
                  <td>
                    {t.min}컷
                    {tiers[i + 1] ? ` ~ ${tiers[i + 1].min - 1}컷` : " 이상"}
                  </td>
                  <td>{t.percent}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="hint">
            등록된 수량 할인이 없습니다. 컷 수가 많다면 견적 단계에서
            협의하세요.
          </p>
        )}
      </section>
      <section>
        <h2>작업 방식</h2>
        <ol className="studioSteps">
          {(studio.process?.length ? studio.process : STANDARD_PROCESS).map(
            (text) => (
              <li key={text}>{testCopy(text)}</li>
            ),
          )}
        </ol>
      </section>
      {facts.length + notes.length > 0 && (
        <section>
          <h2>의뢰 전 확인사항</h2>
          {facts.length > 0 && (
            <table>
              <tbody>
                {facts.map(([name, value]) => (
                  <tr key={name}>
                    <td>{name}</td>
                    <td>{value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div className="studioNotes">
            {notes.map(([title, items]) => (
              <Lines key={title} title={title} items={items} />
            ))}
          </div>
        </section>
      )}
    </>
  );
}

export default function StudioPage({
  studio,
  studios,
  start = 0,
  first,
  product,
  kept,
  openProduct,
  toStudio,
  sample,
  saved,
  savedCount,
  canRequest,
  u,
  api,
  bookmark,
  request,
  open,
  login,
  back,
}) {
  const [tab, show] = useState<string>(
    product ? "works" : first || (start > 0 ? "works" : "products"),
  );
  const [quote, change] = useState(() => {
    const initial = kept || firstQuote(studio);
    return product ? withProduct(studio, initial, product) : initial;
  });
  const tabs = product ? PRODUCT_TABS : TABS;
  const service = studio.services?.find((r) => r.specialty === product);
  const [talk, load] = useState<any>();
  const [failed, fail] = useState("");
  const sheet = useRef<HTMLDialogElement>(null);
  const top = useRef<HTMLDivElement>(null);
  const price = priceOf(studio, quote);
  const marked = saved.includes(studio.id);
  // 저장한 스튜디오가 바뀌어도 보고 있던 추천 순서는 그대로 둔다.
  const [similarIds] = useState(() =>
    similarStudios<any>(studios, studio, saved).map((s) => s.id),
  );
  const similar = similarIds.flatMap(
    (id) => studios.find((s) => s.id === id) || [],
  );

  async function reload() {
    load(await api("studios/" + studio.id));
    fail("");
  }
  const refresh = () => reload().catch((e) => fail(e.message));
  useEffect(() => {
    refresh();
  }, [studio.id, u?.id]);
  useEffect(() => {
    const title = document.title;
    document.title =
      [product, studio.name].filter(Boolean).join(" · ") + " | 빠던";
    return () => {
      document.title = title;
    };
  }, [studio.name, product]);

  function select(id: string) {
    show(id);
    // 아래까지 내려온 상태라면 새로 고른 내용의 처음으로 올라간다.
    if ((top.current?.getBoundingClientRect().top || 0) < 0)
      top.current?.scrollIntoView();
  }
  const counts = {
    products: (studio.services?.length || 0) - (product ? 1 : 0),
    reviews: talk?.reviews?.length,
    questions: talk?.questions.length,
  };
  const save = (label: string) => (
    <button
      className="save"
      aria-pressed={marked}
      aria-label={`${label} ${savedCount}`}
      onClick={() => bookmark(studio.id)}
    >
      <Bookmark size={22} fill={marked ? "currentColor" : "none"} />
      {savedCount.toLocaleString("ko-KR")}
    </button>
  );
  const ask = () => {
    sheet.current?.close();
    // 상품 페이지의 신청서에서 세부 조건을 정한 뒤 의뢰한다.
    if (price && !product) openProduct(quote.service, quote);
    else request(studio, price ? quote : undefined);
  };

  function choose(name: string) {
    if (product) change(withProduct(studio, quote, name));
    openProduct(name, quote);
  }
  function pickProduct(name: string) {
    choose(name);
    if (!product) return;
    show("works");
    window.scrollTo(0, 0);
  }

  const head = (
    <div className="studioHead">
      <div>
        <h1>{product || studio.name}</h1>
        <Professional studio={studio} />
        {studio.portfolioCode && (
          <small>
            테스트 스튜디오 · {studio.portfolioCode} ·{" "}
            {studio.photoSource === "local" ? "촬영 예시" : "AI 생성 예시"}
          </small>
        )}
        <p className="row">
          <MapPin size={16} />
          {[product && studio.name, studio.city, ...categoriesOf(studio)]
            .filter(Boolean)
            .join(" · ")}
        </p>
        {service?.tags?.length > 0 && (
          <p className="tagChips">
            {service.tags.map((tag) => (
              <span key={tag}>#{tag}</span>
            ))}
          </p>
        )}
        {!product && <p className="studioBio">{studio.bio}</p>}
        {!product && heldCuts(studio).length > 0 && (
          <p className="cutChips" aria-label="사진이 있는 컷 종류">
            {heldCuts(studio).map((c) => (
              <span key={c.name}>
                {c.name} {c.count}
              </span>
            ))}
          </p>
        )}
        {sample && (
          <p className="hint">
            시연용 가상 스튜디오입니다. 사진은 AI로 만든 예시이고 요금, 저장
            수도 예시입니다.
          </p>
        )}
      </div>
      <div className="studioStats">
        {canRequest ? (
          save("저장")
        ) : (
          <span className="save">
            <Bookmark size={22} />
            {savedCount.toLocaleString("ko-KR")}
          </span>
        )}
      </div>
    </div>
  );
  const tabBar = (
    <>
      <div ref={top} className="tabTop" />
      <div
        className="studioTabs"
        role="tablist"
        aria-label="스튜디오 정보"
        onKeyDown={(e) => {
          const move = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
          if (!move) return;
          const i = tabs.findIndex(([id]) => id === tab);
          const [id] = tabs[(i + move + tabs.length) % tabs.length];
          select(id);
          document.getElementById("tab-" + id)?.focus();
        }}
      >
        {tabs.map(([id, label]) => (
          <button
            key={id}
            id={"tab-" + id}
            role="tab"
            aria-selected={tab === id}
            aria-controls="studio-panel"
            tabIndex={tab === id ? 0 : -1}
            onClick={() => select(id)}
          >
            {label}
            {counts[id] >= 0 && (
              <small>{counts[id].toLocaleString("ko-KR")}</small>
            )}
          </button>
        ))}
      </div>
    </>
  );
  const panel = (
    <div
      id="studio-panel"
      className="studioPanel"
      role="tabpanel"
      aria-labelledby={"tab-" + tab}
    >
      {tab === "products" && (
        <section>
          <h2>{product ? "다른 상품" : "상품"}</h2>
          <Products studio={studio} except={product} open={pickProduct} />
        </section>
      )}
      {tab === "works" && (
        <Works key={product} studio={studio} start={start} product={product} />
      )}
      {tab === "price" && <PriceAndProcess studio={studio} />}
      {tab === "reviews" && (
        <section>
          <h2>촬영 후기</h2>
          {failed ? (
            <p className="warn">
              {failed} <button onClick={refresh}>다시 시도</button>
            </p>
          ) : !talk ? (
            <p>불러오는 중…</p>
          ) : !talk.reviews?.length ? (
            <p>
              아직 등록된 후기가 없어요. 납품을 완료한 브랜드가 후기를 남길 수
              있어요.
            </p>
          ) : (
            <>
              <p>
                완료된 프로젝트 후기 {talk.reviews.length}건 · 평균{" "}
                {(
                  talk.reviews.reduce((s, r) => s + r.stars, 0) /
                  talk.reviews.length
                ).toFixed(1)}
                점 / 5점
              </p>
              {talk.reviews.map((r, i) => (
                <article className="flowNotice" key={i}>
                  <b aria-label={r.stars + "점"}>{"★".repeat(r.stars)}</b> ·{" "}
                  {r.date}
                  <p>{r.body}</p>
                </article>
              ))}
            </>
          )}
        </section>
      )}
      {tab === "questions" && (
        <section>
          <div className="between">
            <h2>문의</h2>
            {canRequest && (
              <button className="soft" onClick={() => request(studio)}>
                견적 문의 <ArrowRight size={15} />
              </button>
            )}
          </div>
          {talk ? (
            <Questions
              data={talk}
              studio={studio}
              u={u}
              login={login}
              post={api}
              reload={reload}
            />
          ) : failed ? (
            <p className="warn" role="alert">
              {failed} <button onClick={refresh}>다시 시도</button>
            </p>
          ) : (
            <p className="hint">불러오는 중…</p>
          )}
        </section>
      )}
    </div>
  );

  return (
    <article className="studioPage">
      <button className="back" onClick={product ? toStudio : back}>
        <ChevronLeft size={18} /> {product ? studio.name : "스튜디오 목록"}
      </button>
      {product ? (
        <div className="ordering">
          <Gallery key={product} studio={studio} product={product} />
          <aside>
            {head}
            {price && canRequest && (
              <button
                className="quoteButton"
                aria-haspopup="dialog"
                onClick={() => sheet.current?.showModal()}
              >
                <Calculator size={26} />
                <span>
                  <b>모의 견적</b>
                  추가 비용까지 넣어 미리 계산해 보세요
                </span>
                <strong>{won(price.total)}</strong>
                <ChevronRight size={18} />
              </button>
            )}
            {canRequest ? (
              <OrderForm
                studio={studio}
                quote={quote}
                change={change}
                switchProduct={choose}
                submit={ask}
              />
            ) : (
              <Estimate studio={studio} quote={quote} change={change} />
            )}
          </aside>
          <div className="details">
            <p className="studioBio">{studio.bio}</p>
            {tabBar}
            {panel}
          </div>
        </div>
      ) : (
        <>
          {head}
          {tabBar}
          <div className="studioBody">
            {panel}
            <aside className="studioSide">
              <Estimate studio={studio} quote={quote} change={change} />
            </aside>
          </div>
          <Recommended
            studios={similar}
            saved={saved}
            open={open}
            bookmark={canRequest && bookmark}
          />
        </>
      )}

      {canRequest && (
        <div className="studioBar">
          <div className="wrap">
            <div className="barName">
              <b>{product || studio.name}</b>
              <span>{product ? studio.name : startingPrice(studio)}</span>
            </div>
            {price && (
              <button
                className="barPrice"
                onClick={() => sheet.current?.showModal()}
              >
                <span>
                  {product ? "예상 금액" : "모의 견적"} {price.cuts}컷{" "}
                  <ChevronUp size={14} />
                </span>
                <b>{won(price.total)}</b>
              </button>
            )}
            {save("이 스튜디오 저장")}
            {product ? (
              <button className="primary" form="order-form">
                촬영 의뢰하기 <ArrowRight size={15} />
              </button>
            ) : (
              <button className="primary" onClick={ask}>
                촬영 의뢰하기 <ArrowRight size={15} />
              </button>
            )}
          </div>
        </div>
      )}
      {canRequest && (
        <dialog
          ref={sheet}
          className="quoteSheet"
          aria-label="모의 견적"
          onClick={(e) => {
            if (e.target === sheet.current) sheet.current.close();
          }}
        >
          <button
            className="close"
            aria-label="닫기"
            onClick={() => sheet.current?.close()}
          >
            <X />
          </button>
          {product ? (
            <>
              <QuoteBuilder studio={studio} quote={quote} change={change} />
              <button
                className="primary"
                onClick={() => {
                  sheet.current?.close();
                  document.getElementById("order-form")?.scrollIntoView();
                }}
              >
                이 조건으로 신청서 작성하기
              </button>
            </>
          ) : (
            <>
              <Estimate studio={studio} quote={quote} change={change} />
              <button className="primary" onClick={ask}>
                이 조건으로 의뢰하기
              </button>
            </>
          )}
        </dialog>
      )}
    </article>
  );
}
