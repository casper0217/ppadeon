import { useEffect, useState } from "react";
import { api } from "../api";
import { Metrics, Operations, channels, stamp } from "./Operations";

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
  const byId = new Map<number, any>(data.users.map((a) => [a.id, a]));
  const account = (id) => (byId.get(id)?.name || "회원") + " #" + id;
  const related = (a) =>
    data.summary.filter((j) => j.brand === a.id || j.studio === a.id);
  const members = data.users.filter(
    (a) =>
      a.role !== "admin" &&
      (kind === "all" ||
        kind === a.role ||
        (kind === "qa" && a.isQA) ||
        (kind === "paused" && !a.active)) &&
      (a.name + " #" + a.id).toLowerCase().includes(query.trim().toLowerCase()),
  );
  return (
    <section>
      <small>플랫폼 관리자　/　{u.name}</small>
      <h2>
        {page === "members"
          ? "회원 관리"
          : page === "audit"
            ? "변경 이력"
            : page === "reviews"
              ? "입점 심사"
              : page === "catalog"
                ? "체험 업체 관리"
                : "운영 현황"}
      </h2>
      {["reviews", "catalog"].includes(page) && (
        <Operations key={page} {...{ page, data, run, load, busy }} />
      )}
      {page === "members" && (
        <>
          <div className="panel">
            <div className="row adminsearch">
              <input
                type="search"
                aria-label="회원 검색"
                placeholder="회원명 또는 번호 검색"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
              <select
                aria-label="회원 유형"
                value={kind}
                onChange={(e) => filter(e.target.value)}
              >
                <option value="all">전체 회원</option>
                <option value="qa">QA 계정</option>
                <option value="brand">브랜드</option>
                <option value="studio">스튜디오</option>
                <option value="paused">구독 중지</option>
              </select>
            </div>
            <p>검색 결과 {members.length}명</p>
            {members.map((a) => (
              <div className="line" key={a.id}>
                <b>
                  #{a.id} · {a.name} · {channels[a.provider]}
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
                          {j.status}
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
                  {labels[a.role]} · {a.active ? "활성" : "중지"}
                </span>
                <button className="soft" onClick={() => dialog("toggle", a)}>
                  {a.active ? "구독 중지" : "복구"}
                </button>
              </div>
            ))}
          </div>
        </>
      )}
      {page === "admin" && (
        <>
          <div className="stats">
            {["브랜드", "스튜디오", "구독 중지", "진행 중"].map((l, i) => (
              <button
                key={i}
                onClick={() =>
                  i === 3
                    ? document.getElementById("summary")?.scrollIntoView()
                    : (search(""),
                      filter(["brand", "studio", "paused"][i]),
                      go("members"))
                }
              >
                <span>{l}</span>
                <b>
                  {i === 3
                    ? data.summary.filter(
                        (j) => !["거절", "완료", "철회"].includes(j.status),
                      ).length
                    : data.users.filter((a) =>
                        i === 2 ? !a.active : labels[a.role] === l,
                      ).length}
                </b>
              </button>
            ))}
          </div>
          <Metrics users={data.users} go={go} />
          <h3>기업 도입문의</h3>
          <div className="panel">
            {data.inquiries?.length
              ? data.inquiries.map((q) => (
                  <details key={q.id}>
                    <summary>
                      {q.company} · {q.created} UTC
                    </summary>
                    <p>{q.email}</p>
                    <p>{q.message}</p>
                  </details>
                ))
              : "접수된 문의가 없습니다."}
          </div>
          <h3 id="summary">프로젝트 현황</h3>
          <div className="panel">
            {data.summary.map((j) => (
              <p key={j.id}>
                의뢰 #{j.id} · {account(j.brand)} → {account(j.studio)} ·{" "}
                {j.status}
              </p>
            ))}
            {!data.summary.length && "의뢰가 없습니다."}
          </div>
        </>
      )}
      {page === "audit" &&
        (!data.logs.length ? (
          <p>기록된 변경 없음</p>
        ) : (
          data.logs.map((l, i) => <p key={i}>{l}</p>)
        ))}
    </section>
  );
}
