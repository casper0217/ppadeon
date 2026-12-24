import { useState } from "react";
export default function Admin({ page, data, u, labels, dialog, go }) {
  const [query, search] = useState("");
  const [kind, filter] = useState("all");
  const members = data.users.filter(
    (a) =>
      a.role !== "admin" &&
      (kind === "all" || kind === a.role || (kind === "paused" && !a.active)) &&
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
            : "운영 현황"}
      </h2>
      {page === "members" && (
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
              <option value="brand">브랜드</option>
              <option value="studio">스튜디오</option>
              <option value="paused">구독 중지</option>
            </select>
          </div>
          <p>검색 결과 {members.length}명</p>
          {members.map((a) => (
            <div className="line" key={a.id}>
              <b>
                #{a.id} · {a.name}{" "}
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
                의뢰 #{j.id} · 브랜드 #{j.brand} → 스튜디오 #{j.studio} ·{" "}
                {j.status}
              </p>
            ))}
            {!data.summary.length && "의뢰가 없습니다."}
          </div>
        </>
      )}
      {page === "audit" &&
        (!data.logs.length ? (
          <p>기록된 구독 변경 없음</p>
        ) : (
          data.logs.map((l, i) => <p key={i}>{l}</p>)
        ))}
    </section>
  );
}
