import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronRight,
  FileText,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import { api } from "../api";
import { readDraft, writeDraft, clearDraft } from "../components/tabDraft";
import { won } from "../components/fields";
import { worksOf, type StudioProfile } from "../components/studio";

type Offer = {
  id: number;
  studio: number;
  budget: number;
  sample: string;
  due: string;
  scope: string;
};
type Brief = {
  id: number;
  title: string;
  kind: string;
  budget: number;
  deadline: string;
  sample: string;
  due: string;
  quantity: number;
  cuts: number;
  status: string;
  isQA: boolean;
  count?: number;
  returnItem?: boolean;
  criteria?: string;
  products?: { name: string; views: { label: string; count: number }[] }[];
  offers?: Offer[];
  mine?: Offer;
  job?: number;
  chosenStudio?: number;
  revision?: number;
};
type BoardData = { items: Brief[]; canBid: boolean; today: string };
type Props = {
  page: string;
  current: number;
  u?: { id: number; role: string; active: boolean; name: string };
  studios: (StudioProfile & { city?: string })[];
  go: (page: string, id?: number) => void;
  run: (fn: () => Promise<void>) => void;
  busy: boolean;
  publish: () => void;
  reuse: (item: Brief, edit: boolean) => void;
  direct: () => void;
  loginStudio: () => void;
  openStudio: (s: StudioProfile) => void;
};

export function RequestChoices({
  find,
  post,
}: {
  find: () => void;
  post: () => void;
}) {
  return (
    <div className="requestChoices">
      <button type="button" onClick={find}>
        <strong>직접 의뢰하기</strong>
        <span>포트폴리오를 보고 한 곳을 선택해요.</span>
        <b>
          <span>스튜디오 찾기</span> <ArrowRight size={17} />
        </b>
        <svg className="choiceArt" aria-hidden="true" viewBox="0 0 120 116">
          <g transform="rotate(-12 60 60)">
            <rect x="17" y="31" width="19" height="10" rx="3" fill="#607895" />
            <path d="M34 39 44 24H77L85 39" fill="#435f7d" />
            <rect x="9" y="36" width="100" height="62" rx="12" fill="#bccdde" />
            <path d="M9 53h100v30q0 12-12 12H21Q9 95 9 83Z" fill="#394f68" />
            <circle cx="60" cy="64" r="30" fill="white" />
            <circle cx="60" cy="64" r="24" fill="#284b73" />
            <circle cx="60" cy="64" r="17" stroke="#cbdcef" fill="none" />
            <circle cx="54" cy="57" r="6" fill="#dae8f6" />
            <rect x="89" y="41" width="13" height="7" rx="2" fill="white" />
          </g>
        </svg>
      </button>
      <button className="postChoice" type="button" onClick={post}>
        <strong>공개프로젝트로 제안 받기</strong>
        <span>스튜디오와 프리랜서의 제안을 비교해요.</span>
        <b>
          <span>공개프로젝트 등록</span> <ArrowRight size={17} />
        </b>
        <svg className="choiceArt" aria-hidden="true" viewBox="0 0 120 116">
          <rect
            transform="rotate(-14 52 64)"
            x="18"
            y="17"
            width="65"
            height="80"
            rx="8"
            fill="#91a9c5"
          />
          <g transform="rotate(9 64 57)">
            <rect x="31" y="10" width="64" height="85" rx="8" fill="#f7fbff" />
            <rect x="41" y="24" width="21" height="6" rx="3" fill="#284b73" />
            <path
              d="M41 43h44m-44 12h34m-34 12h25"
              stroke="#a6bbd3"
              strokeWidth="4"
              strokeLinecap="round"
            />
          </g>
          <circle
            cx="86"
            cy="84"
            r="21"
            fill="#e3f6ee"
            stroke="#284b73"
            strokeWidth="3"
          />
          <path
            d="m77 84 6 6 12-13"
            fill="none"
            stroke="#12664b"
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>
    </div>
  );
}

function countdown(deadline: string) {
  const now = new Date().toLocaleDateString("sv-SE", {
    timeZone: "Asia/Seoul",
  });
  const days = Math.round((Date.parse(deadline) - Date.parse(now)) / 86400000);
  return days > 0 ? "D-" + days : days === 0 ? "오늘 마감" : "마감";
}
function BriefTitle({ item }: { item: Brief }) {
  return (
    <div className="briefTitle">
      <div className="briefIcon">
        <FileText size={27} />
      </div>
      <div>
        <div className="briefMeta">
          <span className={item.status === "모집 중" ? "recruiting" : ""}>
            {item.status === "모집 중"
              ? item.deadline + " 마감 · " + countdown(item.deadline)
              : item.status}
          </span>
          {item.kind}
          {item.isQA && " · 테스트"}
        </div>
        <h3>{item.title}</h3>
        <small>
          {item.quantity}품목 · {item.cuts}컷　희망 납기 {item.due}
        </small>
      </div>
    </div>
  );
}
function Terms({ offer }: { offer: Offer }) {
  return (
    <>
      <dl className="offerTerms">
        <div>
          <dt>총 견적</dt>
          <dd>{won(offer.budget)}</dd>
        </div>
        <div>
          <dt>테스트 촬영</dt>
          <dd>{offer.sample}</dd>
        </div>
        <div>
          <dt>최종 납기</dt>
          <dd>{offer.due}</dd>
        </div>
      </dl>
      <p className="briefText">{offer.scope}</p>
    </>
  );
}

export default function ShootBoard({
  page,
  current,
  u,
  studios,
  go,
  run,
  busy,
  publish,
  reuse,
  direct,
  loginStudio,
  openStudio,
}: Props) {
  const brand = u?.role === "brand",
    studio = u?.role === "studio";
  const start = page === "requests",
    applied = page === "applications";
  const view = brand ? "mine" : applied ? "applied" : "open";
  const [data, setData] = useState<BoardData>();
  const [error, setError] = useState("");
  const [revision, reload] = useState(0);
  const [editing, edit] = useState(false);
  const [word, search] = useState("");
  const [status, filter] = useState("");
  const [price, cap] = useState("");
  const [until, date] = useState("");
  const [sort, order] = useState("latest");
  const pinKey = "briefs:" + u?.id;
  const [pins, pin] = useState<number[]>(() => readDraft(pinKey) || []);
  const [favorites, onlyPins] = useState(false);
  const [stored, saved] = useState<boolean | null>(null);
  const [notice, announce] = useState("");
  const lastBids = useRef<number[] | null>(null);
  useEffect(() => {
    if (editing || busy || (studio && current && !applied)) return;
    const timer = window.setInterval(() => {
      if (
        !document.hidden &&
        !dialog.current?.open &&
        !document.querySelector(".wizard")
      )
        reload((n) => n + 1);
    }, 10000);
    return () => window.clearInterval(timer);
  }, [studio, current, applied, busy, editing]);
  useEffect(() => {
    // Keep the draft intact while a studio is filling in its proposal.
    if (editing || (studio && current && !applied)) return;
    const refreshOnFocus = () => reload((n) => n + 1);
    window.addEventListener("focus", refreshOnFocus);
    return () => window.removeEventListener("focus", refreshOnFocus);
  }, [studio, current, applied, editing]);
  const [confirm, setConfirm] = useState<"withdraw" | "cancel" | Offer>();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (confirm) dialog.current?.showModal();
    else dialog.current?.close();
  }, [confirm]);
  useEffect(() => {
    let stale = false;
    setError("");
    api("board?view=" + view + "&post=" + current)
      .then((result) => {
        if (stale) return;
        if (brand && current) {
          const ids = (result.items[0]?.offers || []).map((o) => o.id);
          const added = ids.filter(
            (id) => !lastBids.current?.includes(id),
          ).length;
          if (lastBids.current && added)
            announce(`새 제안 ${added}건이 도착했어요.`);
          lastBids.current = ids;
        }
        setData(result);
      })
      .catch((e) => {
        if (!stale) {
          setData(undefined);
          setError(e.message);
        }
      });
    return () => {
      stale = true;
    };
  }, [view, current, revision]);
  const listing = applied ? "지원 내역" : brand ? "내 공개프로젝트" : "공개프로젝트";
  const refresh = (
    <button
      aria-label="공개프로젝트 새로고침"
      className="boardRefresh"
      onClick={() => reload((n) => n + 1)}
    >
      <RefreshCw size={17} />
    </button>
  );
  const listPage = applied ? "applications" : "board";
  const back = (
    <button className="boardBack" onClick={() => go(listPage)}>
      <ArrowLeft size={17} /> {listing}
    </button>
  );
  const list = (data?.items || []).filter(
    (item) => !start || item.status === "모집 중",
  );
  const items = current
    ? list
    : list
        .filter(
          (item) =>
            (!favorites || pins.includes(item.id)) &&
            (!word ||
              (item.title + " " + item.kind)
                .toLowerCase()
                .includes(word.trim().toLowerCase())) &&
            (!status || item.status === status) &&
            (!price || item.budget <= Number(price)) &&
            (!until || item.due <= until),
        )
        .sort((a, b) =>
          sort === "soon"
            ? a.deadline.localeCompare(b.deadline)
            : sort === "high"
              ? b.budget - a.budget
              : b.id - a.id,
        );
  const message = error ? (
    <p role="alert" className="warn">
      {error}
    </p>
  ) : !data ? (
    <p role="status">공개프로젝트를 불러오는 중…</p>
  ) : null;
  if (!current)
    return (
      <section className="shootBoard">
        {start && (
          <>
            <div className="boardRow">
              <h1>어떻게 촬영을 맡길까요?</h1>
              {brand && (
                <button onClick={direct}>
                  바로 의뢰서 작성 <ChevronRight size={16} />
                </button>
              )}
            </div>
            <RequestChoices find={() => go("explore")} post={publish} />
          </>
        )}
        <div className="boardRow">
          {start ? (
            <h2>
              {brand ? "모집 중인 내 공개프로젝트" : "모집 중인 공개프로젝트"}{" "}
              <em>{items.length}</em>
            </h2>
          ) : (
            <h1>{listing}</h1>
          )}
          <div className="boardButtons">
            {start ? (
              <button onClick={() => go("board")}>
                전체 보기 <ArrowRight size={16} />
              </button>
            ) : (
              <>
                {refresh}
                {brand ? (
                  <button
                    className="primary"
                    onClick={publish}
                    disabled={!u.active}
                  >
                    <Plus size={16} />
                    공개프로젝트 등록
                  </button>
                ) : !u ? (
                  <button className="soft" onClick={publish}>
                    브랜드 공개프로젝트 등록
                  </button>
                ) : (
                  <button
                    className="soft"
                    onClick={() => go(applied ? "board" : "applications")}
                  >
                    {applied ? "공개프로젝트 찾기" : "내 지원 내역"}
                  </button>
                )}
              </>
            )}
          </div>
        </div>
        {!start && (
          <p>
            {brand
              ? "제안을 비교하고 한 팀을 선정하면 내 프로젝트에서 견적과 일정을 조율할 수 있어요."
              : applied
                ? "제출한 제안과 선정 결과를 확인하세요."
                : "승인된 스튜디오와 프리랜서가 포트폴리오로 지원할 수 있어요."}
          </p>
        )}
        {!applied && studio && data && !data.canBid && (
          <button className="soft" onClick={() => go("profile")}>
            입점 정보 확인
          </button>
        )}
        {message}
        {!start && !!list.length && (
          <div className="flowTools">
            <input
              type="search"
              aria-label="공개프로젝트 검색"
              placeholder="제목·촬영 분야 검색"
              value={word}
              onChange={(e) => search(e.target.value)}
            />
            {(brand || applied) && (
              <select
                aria-label="모집 상태"
                value={status}
                onChange={(e) => filter(e.target.value)}
              >
                <option value="">전체 상태</option>
                {["모집 중", "모집 마감", "선정 완료", "미선정", "취소"].map(
                  (s) => (
                    <option key={s}>{s}</option>
                  ),
                )}
              </select>
            )}
            <input
              type="number"
              min="1"
              aria-label="최대 예산"
              placeholder="최대 예산 (원)"
              value={price}
              onChange={(e) => cap(e.target.value)}
            />
            <label>
              납기까지{" "}
              <input
                type="date"
                value={until}
                onChange={(e) => date(e.target.value)}
              />
            </label>
            <select
              aria-label="공개프로젝트 정렬"
              value={sort}
              onChange={(e) => order(e.target.value)}
            >
              <option value="latest">최신순</option>
              <option value="soon">마감 임박순</option>
              <option value="high">예산 높은순</option>
            </select>
            {studio && !applied && (
              <label>
                <input
                  type="checkbox"
                  checked={favorites}
                  onChange={(e) => onlyPins(e.target.checked)}
                />
                관심 프로젝트만
              </label>
            )}
            <button
              onClick={() => {
                onlyPins(false);
                search("");
                cap("");
                filter("");
                date("");
                order("latest");
              }}
            >
              초기화
            </button>
          </div>
        )}
        <div className="briefList">
          {items.map((item) => (
            <article key={item.id}>
              <BriefTitle item={item} />
              <div className="boardBudget">
                <small>희망 총예산</small>
                <strong>{won(item.budget)}</strong>
              </div>
              <button className="soft" onClick={() => go(listPage, item.id)}>
                {item.job
                  ? "선정 결과"
                  : brand && item.count
                    ? "제안 " +
                      item.count +
                      (item.count > 1 ? "건 비교" : "건 보기")
                    : item.mine
                      ? "내 지원 보기"
                      : "공개프로젝트 보기"}
              </button>
            </article>
          ))}
          {!message && !items.length && (
            <div className="boardEmpty">
              <FileText size={26} />
              <b>
                {list.length
                  ? "조건에 맞는 공개프로젝트가 없어요."
                  : applied
                    ? "아직 지원한 공개프로젝트가 없어요."
                    : brand && !start
                      ? "등록한 공개프로젝트가 없어요."
                      : "현재 모집 중인 공개프로젝트가 없어요."}
              </b>
              {applied ? (
                <button className="soft" onClick={() => go("board")}>
                  공개프로젝트 보기
                </button>
              ) : (
                !u && <button onClick={loginStudio}>작업자 로그인</button>
              )}
            </div>
          )}
        </div>
      </section>
    );

  const item = items[0];
  if (!item || !data || error)
    return (
      <section className="shootBoard">
        {back}
        {message}
        {refresh}
      </section>
    );
  const open = item.status === "모집 중";
  const pending = open || item.status === "모집 마감";
  const target = "board/" + item.id + "/";
  const activeDraft = [
    "offer",
    u?.id,
    item.id,
    item.revision || 0,
    item.mine?.id || 0,
  ].join(":");
  const draft = studio ? readDraft(activeDraft) : null;
  const selected = typeof confirm === "object" ? confirm : undefined;
  const selection = studios.find((s) => s.id === selected?.studio);
  function proceed() {
    if (!confirm || busy) return;
    setConfirm(undefined);
    run(async () => {
      if (selected)
        go("brand", await api(target + "select", { bid: selected.id }));
      else {
        await api(
          target + confirm,
          confirm === "withdraw" ? { bid: item.mine?.id } : {},
        );
        go("board");
      }
    });
  }
  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    run(async () => {
      await api(target + "apply", {
        ...values,
        revision: item.revision || 0,
        ...(editing ? { replace: item.mine?.id } : {}),
      });
      clearDraft(activeDraft);
      saved(null);
      edit(false);
      reload((n) => n + 1);
      if (!applied) go("applications", item.id);
    });
  };
  return (
    <section className="shootBoard">
      <div className="boardRow">
        {back}
        {refresh}
      </div>
      <div className="boardRow">
        <h1>
          {brand
            ? "받은 제안 비교"
            : item.mine
              ? "내 지원 내역"
              : "공개프로젝트 상세"}
        </h1>
        {studio && open && !applied && (
          <button
            type="button"
            className="soft"
            aria-pressed={pins.includes(item.id)}
            onClick={() => {
              const next = pins.includes(item.id)
                ? pins.filter((id) => id !== item.id)
                : [...pins, item.id];
              pin(next);
              announce(
                writeDraft(pinKey, next)
                  ? "이 탭에서 최대 12시간 유지돼요."
                  : "저장 공간이 부족해 이 화면에서만 유지돼요.",
              );
            }}
          >
            {pins.includes(item.id) ? "★ 관심 해제" : "☆ 관심 프로젝트 저장"}
          </button>
        )}
        {item.job && u && (
          <button className="primary" onClick={() => go(u.role, item.job)}>
            프로젝트 열기 <ArrowRight size={16} />
          </button>
        )}
      </div>
      {studio && notice && <p role="status">{notice}</p>}
      <div className="briefSummary">
        <div className="boardRow">
          <BriefTitle item={item} />
          <div className="boardBudget">
            <small>희망 총예산</small>
            <strong>{won(item.budget)}</strong>
          </div>
        </div>
        <p>
          희망 테스트 촬영 {item.sample}　·　지원 마감 {item.deadline} 23:59
          (한국 시간)
        </p>
        {item.products && (
          <details open={!brand}>
            <summary>
              촬영 품목 및 가이드 ·{" "}
              {item.returnItem ? "제품 반환 요청" : "반환 불필요"}
            </summary>
            {item.products.map((p) => (
              <p key={p.name}>
                <b>{p.name}</b>　
                {p.views.map((v) => v.label + " " + v.count + "컷").join(" · ")}
              </p>
            ))}
            <p className="briefText">{item.criteria}</p>
          </details>
        )}
      </div>
      {brand ? (
        <>
          <div className="boardButtons">
            {open && !item.offers?.length && (
              <button className="soft" onClick={() => reuse(item, true)}>
                공개프로젝트 수정
              </button>
            )}
            <button className="soft" onClick={() => reuse(item, false)}>
              같은 조건으로 새 공개프로젝트
            </button>
          </div>
          <p role="status">{notice || "새 지원은 10초마다 확인해요."}</p>
          <h2>
            지원자 <em>{item.offers?.length}</em>
          </h2>
          <p>
            {item.offers?.length
              ? "다른 지원자에게는 이름과 제안 금액이 공개되지 않아요."
              : open
                ? "아직 도착한 제안이 없어요. 스튜디오와 프리랜서가 지원할 수 있어요."
                : "받은 제안이 없어요."}
          </p>
          <div className="offerGrid">
            {item.offers?.map((offer) => {
              const s = studios.find((x) => x.id === offer.studio);
              const expired = [offer.sample, item.sample].some(
                (d) => d < data.today,
              );
              return (
                <article key={offer.id}>
                  {item.job && (
                    <div className="briefMeta">
                      <span
                        className={
                          offer.studio === item.chosenStudio ? "recruiting" : ""
                        }
                      >
                        {offer.studio === item.chosenStudio
                          ? "선정 완료"
                          : "미선정"}
                      </span>
                    </div>
                  )}
                  {s ? (
                    <button
                      className="offerPortfolio"
                      onClick={() => openStudio(s)}
                    >
                      <span>
                        {worksOf(s)
                          .slice(0, 3)
                          .map((w, n) => (
                            <img key={n} src={w.src} alt="" />
                          ))}
                      </span>
                      <strong>
                        {s.name} <ChevronRight size={16} />
                      </strong>
                      <small>
                        {s.freelance
                          ? "프리랜서 · " + s.freelance.duty
                          : "스튜디오"}{" "}
                        · {s.city} · 포트폴리오 보기
                      </small>
                    </button>
                  ) : (
                    <b>현재 프로필을 확인할 수 없는 지원자</b>
                  )}
                  <Terms offer={offer} />
                  {pending && (
                    <button
                      className="soft"
                      disabled={!s || expired || busy}
                      onClick={() => setConfirm(offer)}
                    >
                      {expired ? "테스트 촬영일 경과" : "이 제안 선택"}
                    </button>
                  )}
                </article>
              );
            })}
          </div>
          {pending && (
            <button className="boardBack" onClick={() => setConfirm("cancel")}>
              공개프로젝트 취소
            </button>
          )}
        </>
      ) : item.mine && !editing ? (
        <div className="myOffer">
          <h2>제출한 제안</h2>
          <Terms offer={item.mine} />
          {open && data.canBid && (
            <button className="primary" onClick={() => edit(true)}>
              제안 수정
            </button>
          )}
          {open && (
            <button className="soft" onClick={() => setConfirm("withdraw")}>
              지원 취소
            </button>
          )}
        </div>
      ) : !u ? (
        <button className="primary" onClick={loginStudio}>
          로그인 후 지원
        </button>
      ) : !data.canBid ? (
        <button className="soft" onClick={() => go("profile")}>
          입점 승인 및 포트폴리오 확인
        </button>
      ) : (
        open && (
          <form
            key={activeDraft}
            className="offerForm"
            onSubmit={submit}
            onChange={(e) => {
              saved(
                writeDraft(
                  activeDraft,
                  Object.fromEntries(new FormData(e.currentTarget)),
                ),
              );
            }}
          >
            {(stored !== null || draft) && (
              <small role="status">
                {stored === false
                  ? "임시 저장 실패 · 이 페이지를 닫지 마세요."
                  : "이 탭에서 최대 12시간 임시 저장돼요."}
              </small>
            )}
            <h2>{editing ? "제안 수정" : "지원서 작성"}</h2>
            <p>
              {u.name}의 공개 포트폴리오가 함께 표시됩니다. 작성한 제안은 해당
              브랜드만 볼 수 있어요.
            </p>
            <div className="boardInputs">
              <label>
                총 제안 금액 (원)
                <input
                  required
                  inputMode="numeric"
                  pattern="[0-9]+"
                  maxLength={9}
                  name="budget"
                  defaultValue={draft?.budget ?? item.mine?.budget}
                  placeholder={String(item.budget)}
                />
              </label>
              <label>
                테스트 촬영일
                <input
                  required
                  type="date"
                  name="sample"
                  min={new Date(Date.parse(item.deadline) + 86400000)
                    .toISOString()
                    .slice(0, 10)}
                  defaultValue={
                    draft?.sample ?? item.mine?.sample ?? item.sample
                  }
                />
              </label>
              <label>
                최종 납기일
                <input
                  required
                  type="date"
                  name="due"
                  min={data.today}
                  defaultValue={draft?.due ?? item.mine?.due ?? item.due}
                />
              </label>
            </div>
            <label>
              작업 범위와 포함 비용
              <textarea
                required
                name="scope"
                defaultValue={draft?.scope ?? item.mine?.scope}
                maxLength={800}
                rows={4}
                placeholder="예) 배경 제거, 색상 보정, 무료 수정 1회 포함"
              />
            </label>
            <button type="submit" className="primary" disabled={busy}>
              {editing ? "변경 사항 저장" : "지원서 제출"}{" "}
              <ArrowRight size={17} />
            </button>
            {editing && (
              <button
                type="button"
                className="soft"
                onClick={() => {
                  clearDraft(activeDraft);
                  saved(null);
                  edit(false);
                }}
              >
                수정 취소
              </button>
            )}
          </form>
        )
      )}
      <dialog
        ref={dialog}
        className="boardConfirm"
        aria-labelledby="board-question"
        onCancel={() => setConfirm(undefined)}
      >
        <button
          className="close"
          aria-label="닫기"
          onClick={() => setConfirm(undefined)}
        >
          <X />
        </button>
        <h2 id="board-question">
          {selected
            ? "이 제안으로 진행할까요?"
            : confirm === "withdraw"
              ? "지원을 취소할까요?"
              : "공개프로젝트를 취소할까요?"}
        </h2>
        {selected ? (
          <>
            <h3>{selection?.name}</h3>
            <Terms offer={selected} />
            <p>
              모집이 마감되고 선택한 작업자와 프로젝트 채팅이 열려요. 견적과
              일정은 이후에 확정합니다.
            </p>
          </>
        ) : (
          <p>
            {confirm === "withdraw"
              ? "제출한 제안이 삭제됩니다. 모집 중에는 다시 지원할 수 있어요."
              : "모집을 종료하고 모든 지원자에게 취소로 표시합니다. 되돌릴 수 없어요."}
          </p>
        )}
        <div className="boardButtons">
          <button className="soft" onClick={() => setConfirm(undefined)}>
            돌아가기
          </button>
          <button className="primary" disabled={busy} onClick={proceed}>
            <Check size={16} />
            {selected ? "선정하고 프로젝트 시작" : "취소 확정"}
          </button>
        </div>
      </dialog>
    </section>
  );
}
