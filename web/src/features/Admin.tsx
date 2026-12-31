import { displayStage } from "../components/fields";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { Operations, channels, stamp } from "./Operations";
import { RefreshCw } from "lucide-react";
import AdminDashboard, {
  AuditList,
  Scope,
  Pager,
  inScope,
} from "./AdminDashboard";

export function DemoChatViewer() {
  const [accounts, setAccounts] = useState<any[]>([]);
  const [turns, setTurns] = useState<any[]>([]);
  const [account, setAccount] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    let active = true;
    api("admin/chatbot/accounts")
      .then((result) => {
        if (active) setAccounts(result.accounts);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    let active = true;
    setTurns([]);
    setError("");
    if (!account) {
      setLoading(false);
      return () => {
        active = false;
      };
    }
    setLoading(true);
    api(`admin/chatbot/history?account_id=${encodeURIComponent(account)}`)
      .then((result) => {
        if (active) setTurns(result.turns);
      })
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [account]);
  return (
    <div className="panel" aria-label="고객 대화 열람">
      <h3>고객 대화 열람 · 로컬 시연</h3>
      <p>
        시연 계정의 대화만 사용하세요. 열람은 기록되며 2027년 1월 12일 0시(한국
        시간)에 종료됩니다.
      </p>
      <label>
        브랜드 계정{" "}
        <select
          aria-label="대화 열람 계정"
          value={account}
          onChange={(e) => setAccount(e.target.value)}
        >
          <option value="">계정 선택</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              #{a.id} · {a.name}
            </option>
          ))}
        </select>
      </label>
      {loading && <p>대화 내역을 불러오고 있습니다.</p>}
      {error && <p role="alert">{error}</p>}
      {account && !loading && !error && !turns.length && (
        <p>표시할 대화가 없습니다.</p>
      )}
      {turns.map((t) => (
        <div key={t.id} className="panel">
          <small>{t.created}</small>
          <p>
            <strong>질문</strong> {t.question}
          </p>
          <p>
            <strong>답변</strong> {t.response?.answer}
          </p>
        </div>
      ))}
    </div>
  );
}
function QaLoginDialog({ member, close }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [password, reveal] = useState("");
  const [pending, wait] = useState(false);
  const [message, notify] = useState("");
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    const hide = () => dialog.close();
    const visibility = () => {
      if (document.hidden) hide();
    };
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("pagehide", hide);
    return () => {
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("pagehide", hide);
    };
  }, []);
  useEffect(() => {
    if (!password) return;
    const id = window.setTimeout(() => ref.current?.close(), 30000);
    return () => window.clearTimeout(id);
  }, [password]);
  async function submit(e) {
    e.preventDefault();
    if (pending) return;
    const input = e.currentTarget.elements.namedItem("reauth");
    const request = api("admin/qa-login/" + member.id, {
      password: input.value,
    });
    input.value = "";
    wait(true);
    notify("");
    try {
      const result = await request;
      if (ref.current?.open && !document.hidden) reveal(result.password);
    } catch (error) {
      notify(error instanceof Error ? error.message : "조회하지 못했습니다.");
    } finally {
      wait(false);
    }
  }
  async function copy(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      notify(label + " 복사 완료 · 창을 닫아도 클립보드에 남습니다.");
    } catch {
      notify("복사할 내용을 직접 선택해 주세요.");
    }
  }
  return (
    <dialog
      className="qa-login"
      ref={ref}
      onClose={close}
      aria-labelledby="qa-title"
    >
      <div className="between">
        <h3 id="qa-title">QA 로그인 정보</h3>
        <button type="button" onClick={close}>
          닫기
        </button>
      </div>
      <p>
        {member.name} · #{member.id}
      </p>
      <small>이메일 아이디</small>
      <div className="qa-value">
        <code>{member.qaLogin}</code>
        <button onClick={() => copy(member.qaLogin, "아이디")}>
          아이디 복사
        </button>
      </div>
      {password ? (
        <>
          <small>QA 비밀번호</small>
          <div className="qa-value">
            <code>{password}</code>
            <button onClick={() => copy(password, "비밀번호")}>
              비밀번호 복사
            </button>
          </div>
          <p>30초 후 또는 탭을 벗어나면 창이 닫힙니다.</p>
        </>
      ) : (
        <form onSubmit={submit}>
          <label>
            관리자 비밀번호
            <input
              type="password"
              name="reauth"
              autoComplete="off"
              autoFocus
              required
              maxLength={128}
              disabled={pending}
            />
          </label>
          <p>선택한 계정만 30초간 표시되며 조회 이력이 남습니다.</p>
          <button className="primary" disabled={pending}>
            {pending ? "확인 중…" : "비밀번호 확인"}
          </button>
        </form>
      )}
      <div role="status">{message}</div>
    </dialog>
  );
}

export default function Admin({
  page,
  data,
  u,
  labels,
  dialog,
  go,
  run,
  load,
  busy,
}) {
  const [query, search] = useState("");
  const [kind, filter] = useState("all");
  const [scope, choose] = useState("all");
  const [index, turn] = useState(0);
  const [updated, setUpdated] = useState(Date.now);
  useEffect(() => setUpdated(Date.now()), [data]);
  function reset(value: string) {
    choose(value);
    filter("all");
    search("");
    turn(0);
  }
  function showMembers(type: string, id?: number) {
    filter(type);
    search(id ? "#" + id : "");
    turn(0);
    go("members");
  }
  const [selected, select] = useState<number | null>(null);
  const selectedQA = data.users.find(
    (a) => a.id === selected && a.active && a.qaLogin,
  );
  const byId = new Map<number, any>(data.users.map((a) => [a.id, a]));
  const account = (id) => (byId.get(id)?.name || "회원") + " #" + id;
  const related = (a) =>
    data.summary.filter((j) => j.brand === a.id || j.studio === a.id);
  const members = data.users.filter(
    (a) =>
      inScope(a, scope) &&
      (kind === "all" || (kind === "studio" ? a.role==="studio"&&a.memberType!=="freelancer" :
        kind === "freelancer" ? a.memberType==="freelancer" : kind==="pending" ? a.onboarding :
        kind==="paused" ? !a.active : kind===a.role&&!a.onboarding)) &&
      (/^#\d+$/.test(query.trim())
        ? "#" + a.id === query.trim()
        : [a.name, "#" + a.id, a.qaLogin, a.portfolioCode]
            .join(" ")
            .toLowerCase()
            .includes(query.trim().toLowerCase())),
  );
  const start =
    Math.min(index, Math.max(0, Math.ceil(members.length / 10) - 1)) * 10;
  return (
    <section className="adRoot">
      <div className="adTop">
        <div>
          <small>플랫폼 관리자　/　{u.name}</small>
          <h2>
            {page === "members"
              ? "회원 관리"
              : page === "audit"
                ? "변경 이력"
                : page === "reviews"
                  ? "입점 심사"
                  : "운영 현황"}
          </h2>
        </div>
        <div className="adControls">
          {page !== "audit" && <Scope value={scope} change={reset} />}
          <button
            className="adAction"
            disabled={busy}
            onClick={() => run(load)}
            aria-label="관리자 새로고침"
            title="한국 시간 기준 최근 갱신"
          >
            <RefreshCw size={15} />
            {new Date(updated).toLocaleTimeString("ko-KR", {
              timeZone: "Asia/Seoul",
              hour12: false,
            })}{" "}
            갱신
          </button>
        </div>
      </div>
      {page === "reviews" && (
        <Operations
          key={scope}
          data={{ ...data, users: data.users.filter((u) => inScope(u, scope)) }}
          {...{ run, load, busy }}
        />
      )}
      {page === "members" && (
        <>
          {selectedQA && (
            <QaLoginDialog member={selectedQA} close={() => select(null)} />
          )}
          <div className="panel">
            <div className="row adminsearch">
              <input
                type="search"
                aria-label="회원 검색"
                placeholder="회원명, 번호, 폴더 코드, QA 이메일 검색"
                value={query}
                onChange={(e) => {
                  search(e.target.value);
                  turn(0);
                }}
              />
              <select
                aria-label="회원 유형"
                value={kind}
                onChange={(e) => {
                  filter(e.target.value);
                  turn(0);
                }}
              >
                <option value="all">전체 회원</option>
                <option value="brand">브랜드</option>
                <option value="studio">스튜디오</option>
                <option value="freelancer">프리랜서</option>
                <option value="pending">회원 정보 미등록</option>
                <option value="paused">구독 중지</option>
              </select>
            </div>
            <div className="adHead">
              <p>검색 결과 {members.length}명</p>
              <button className="adAction" onClick={() => reset("all")}>
                필터 초기화
              </button>
            </div>
            {members.slice(start, start + 10).map((a) => (
              <div className="line" key={a.id}>
                <b>
                  #{a.id} · {a.name} · {channels[a.provider]}
                  {a.portfolioCode && (
                    <small>　포트폴리오 {a.portfolioCode}</small>
                  )}
                  {a.qaLogin && (
                    <span className="qa-id">
                      <code>{a.qaLogin}</code>
                      {a.active && (
                        <button type="button" onClick={() => select(a.id)}>
                          비밀번호 보기
                        </button>
                      )}
                    </span>
                  )}
                  {a.role === "studio" && a.cover && (
                    <button
                      type="button"
                      className="ops-profile"
                      onClick={() => dialog("detail", a)}
                    >
                      <img src={a.cover} loading="lazy" alt="" />
                      {a.review === "approved"
                        ? a.active
                          ? "공개"
                          : "중지"
                        : a.review === "pending"
                          ? "심사 중"
                          : "보완 요청"}
                      {" · "}포트폴리오 보기
                    </button>
                  )}
                  {related(a).length > 0 && (
                    <details className="ops-links">
                      <summary>연결된 의뢰 {related(a).length}건</summary>
                      {related(a).map((j) => (
                        <span key={j.id}>
                          의뢰 #{j.id} ·{" "}
                          {account(j.brand === a.id ? j.studio : j.brand)} ·{" "}
                          {displayStage(j.status)}
                        </span>
                      ))}
                    </details>
                  )}
                  <small className="ops-meta">
                    가입 {stamp(a.joined)} · 최근 로그인 {stamp(a.lastLogin)}{" "}
                    (한국 시간)
                  </small>
                  {data.companies?.[a.id] && (
                    <small>
                      {" "}
                      · {data.companies[a.id].industry} ·{" "}
                      {data.companies[a.id].size}
                    </small>
                  )}
                </b>
                <span>
                  {a.onboarding?"회원 정보 미등록":a.memberType==="freelancer"?"프리랜서":a.memberType==="business"?"사업자 · "+labels[a.role]:labels[a.role]} · {a.active ? "활성" : "중지"}
                </span>
                <button className="soft" onClick={() => dialog("toggle", a)}>
                  {a.active ? "구독 중지" : "복구"}
                </button>
              </div>
            ))}
            <Pager
              page={index}
              change={turn}
              total={members.length}
              size={10}
            />
          </div>
        </>
      )}
      {page === "admin" && (
        <AdminDashboard
          data={data}
          scope={scope}
          key={scope}
          members={showMembers}
          review={() => go("reviews")}
          audit={() => go("audit")}
        />
      )}
      {page === "audit" && <AuditList logs={data.logs} />}
    </section>
  );
}
