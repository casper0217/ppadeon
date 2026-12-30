import { useState } from "react";
import { api } from "../api";
import { captionOf, worksOf } from "../components/studio";
import "../styles/operations.css";

export const channels = {
  google: "구글",
  kakao: "카카오",
  naver: "네이버",
  email: "이메일",
  demo: "데모",
};
export const stamp = (value) =>
  value
    ? new Date(value * 1000).toLocaleString("ko-KR", {
        timeZone: "Asia/Seoul",
        dateStyle: "short",
        timeStyle: "short",
      })
    : "기록 없음";
const status = {
  pending: "심사 대기",
  approved: "승인",
  returned: "보완 요청",
};

export function Metrics({ users, go }) {
  const members = users.filter(
    (u) =>
      ["brand", "studio"].includes(u.role) && u.provider !== "demo" && !u.isQA,
  );
  const recent = members.filter(
    (u) => u.joined && u.joined * 1000 >= Date.now() - 7 * 86400000,
  );
  const waiting = users.filter((u) => u.review === "pending").length;
  return (
    <section className="ops panel">
      <div className="ops-tools">
        <h3>가입 경로 · 실회원 {members.length}명</h3>
        <button onClick={() => go("reviews")}>
          입점 심사 대기 {waiting}건 →
        </button>
      </div>
      <p>
        QA 계정 {users.filter((u) => u.isQA).length}명 제외 · 최근 7일 가입{" "}
        {recent.length}명 · 가입일 미기록{" "}
        {members.filter((u) => !u.joined).length}명
      </p>
      {Object.entries(channels)
        .filter(([k]) => k !== "demo")
        .map(([k, label]) => {
          const count = members.filter((u) => u.provider === k).length;
          return (
            <div className="ops-bar" key={k}>
              <span>{label}</span>
              <progress
                max={members.length || 1}
                value={count}
                aria-label={label}
              />
              <strong>{count}명</strong>
            </div>
          );
        })}
    </section>
  );
}

export function Operations({ data, run, load, busy }) {
  const [query, search] = useState("");
  const [filter, select] = useState("pending");
  const rows = data.users.filter((u) => u.role === "studio" && u.cover);
  const items = rows.filter(
    (u) =>
      (filter === "all" || u.review === filter) &&
      (u.name + " #" + u.id + " " + (u.city || ""))
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const review = (body) =>
    run(async () => {
      await api("admin/review", body);
      await load();
    });
  return (
    <section className="ops">
      <p>포트폴리오 제출 건을 심사합니다. 보완 사유는 신청자에게 전달됩니다.</p>
      <div className="ops-tools">
        <input
          type="search"
          placeholder="업체명, 번호, 지역"
          aria-label="업체 검색"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <select
          aria-label="상태"
          value={filter}
          onChange={(e) => select(e.target.value)}
        >
          <option value="all">전체</option>
          {Object.entries(status).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <strong>{items.length}건</strong>
      </div>
      {!items.length && <p>해당 업체가 없습니다.</p>}
      {items.map((u) => (
        <article key={u.id + "-" + u.version} className="panel">
          <h3>
            {u.name} · {status[u.review]}
          </h3>
          <small>
            #{u.id} · {u.city} · {u.categories?.join(" / ")}
          </small>
          <p>{u.bio}</p>
          <p>
            {u.services
              ?.map(
                (s) =>
                  s.specialty +
                  " " +
                  s.price.toLocaleString() +
                  "원/" +
                  s.unit +
                  (s.status && s.status !== "공개" ? ` (${s.status})` : ""),
              )
              .join(" · ")}
          </p>
          <div className="ops-photos">
            {worksOf(u).map((work) => (
              <a key={work.src} href={work.src} target="_blank" rel="noreferrer">
                <img
                  loading="lazy"
                  src={work.src}
                  alt={u.name + " " + captionOf(work)}
                />
                <small>{work.cut || "컷 종류 확인 중"}</small>
              </a>
            ))}
          </div>
          {u.reason && <p>보완 사유 · {u.reason}</p>}
          {u.review === "pending" && (
            <form
              className="ops-tools"
              onSubmit={(e) => {
                e.preventDefault();
                const reason = new FormData(e.currentTarget).get("reason");
                review({
                  id: u.id,
                  version: u.version,
                  decision: "returned",
                  reason,
                });
              }}
            >
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  review({
                    id: u.id,
                    version: u.version,
                    decision: "approved",
                  })
                }
              >
                승인하고 공개
              </button>
              <input
                name="reason"
                placeholder="보완 요청 사유"
                maxLength={300}
                required
              />
              <button type="submit" className="soft" disabled={busy}>
                보완 요청
              </button>
            </form>
          )}
        </article>
      ))}
    </section>
  );
}
