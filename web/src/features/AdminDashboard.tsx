import { displayStage } from "../components/fields";
import { useState } from "react";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  CalendarClock,
  Download,
  FolderKanban,
  Search,
  Store,
  Users,
  X,
  Mail,
  History,
} from "lucide-react";
import { channels } from "./Operations";
import "../styles/dashboard.css";

type Member = {
  id: number;
  role: string;
  name: string;
  provider: string;
  memberType?: string;
  onboarding?: boolean;
  isQA?: boolean;
  review: string;
  cover?: string;
  active: number;
  joined?: number;
};
type Summary = {
  id: number;
  status: string;
  brand: number;
  studio: number;
  due: string | null;
};
type Row = Summary & { buyer: string; supplier: string; left: number | null };
const stages = [
  ["견적 협의", "견적 요청", "재견적 요청", "견적 검토"],
  ["제품 전달", "제품 전달 대기", "제품 수령 대기"],
  ["테스트 촬영", "샘플 촬영", "샘플 수정", "샘플 검토", "샘플 승인"],
  ["본 촬영", "일정 검토", "일정 확정", "본 촬영"],
  ["납품 검수", "납품 검수", "수정 요청", "수정비 협의", "수정비 검토"],
  ["완료", "완료"],
  ["반려 · 철회", "거절", "철회"],
];
export function inScope(user: Member, scope: string) {
  if (!user || !["brand", "studio"].includes(user.role)) return false;
  if (scope === "qa") return !!user.isQA;
  if (scope === "real") return !user.isQA && user.provider !== "demo";
  return true;
}
const ongoing = (j: Summary) => !["거절", "철회", "완료"].includes(j.status);
const urgent = (j: Row) => j.left !== null && j.left <= 3;
const dueLabel = (days: number | null) =>
  days === null
    ? ""
    : days < 0
      ? -days + "일 지연"
      : days === 0
        ? "오늘"
        : "D-" + days;

export function Scope({ value, change }) {
  return (
    <div className="adScope" role="group" aria-label="회원과 프로젝트 범위">
      {[
        ["all", "전체"],
        ["real", "실회원"],
        ["qa", "QA"],
      ].map(([key, name]) => (
        <button
          key={key}
          aria-pressed={value === key}
          onClick={() => change(key)}
        >
          {name}
        </button>
      ))}
    </div>
  );
}

export function Pager({ page, change, total, size }) {
  const count = Math.ceil(total / size);
  if (count <= 1) return null;
  const index = Math.min(page, count - 1);
  return (
    <div className="adPager">
      <button
        aria-label="이전 페이지"
        disabled={!index}
        onClick={() => change(index - 1)}
      >
        <ChevronLeft size={16} />
      </button>
      <span>
        {index + 1} / {count}
      </span>
      <button
        aria-label="다음 페이지"
        disabled={index >= count - 1}
        onClick={() => change(index + 1)}
      >
        <ChevronRight size={16} />
      </button>
    </div>
  );
}

function exportRows(rows: Row[], today: string) {
  const cell = (raw: unknown) => {
    const text = String(raw ?? "").replace(/[\u0000-\u001f]/g, " ");
    const safe = /^[\s\uFEFF]*[=+@-]/.test(text) ? "'" + text : text;
    return '"' + safe.replaceAll('"', '""') + '"';
  };
  const csv = [
    ["의뢰 번호", "브랜드", "스튜디오", "단계", "확정 납기일", "일정 안내"],
    ...rows.map((j) => [
      j.id,
      j.buyer,
      j.supplier,
      displayStage(j.status),
      j.due,
      dueLabel(j.left),
    ]),
  ]
    .map((row) => row.map(cell).join(","))
    .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }),
  );
  a.download = "ppadeon-projects-" + today + ".csv";
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function AuditList({ logs }: { logs: string[] }) {
  const [query, search] = useState("");
  const [page, turn] = useState(0);
  const matches = logs.filter((l) =>
    l.toLowerCase().includes(query.toLowerCase().trim()),
  );
  return (
    <div className="adBox">
      <div className="adHead">
        <h3>최근 기록 · {matches.length}건</h3>
        <input
          type="search"
          aria-label="변경 이력 검색"
          placeholder="회원 번호, 작업, 사유 검색"
          value={query}
          onChange={(e) => {
            search(e.target.value);
            turn(0);
          }}
        />
      </div>
      {matches.slice(page * 12, page * 12 + 12).map((entry, i) => (
        <p className="adLog" key={i}>
          {entry}
        </p>
      ))}
      {!matches.length && <p>일치하는 기록이 없습니다.</p>}
      <div className="adHead">
        <small>최근 100건에서 검색</small>
        <Pager page={page} change={turn} total={matches.length} size={12} />
      </div>
    </div>
  );
}

export default function AdminDashboard({
  data,
  scope,
  members,
  review,
  audit,
}) {
  const [query, search] = useState("");
  const [group, filter] = useState("all");
  const [sort, order] = useState("recent");
  const [page, turn] = useState(0);
  const [inquiry, lookup] = useState("");
  const now = Date.now();
  const today = new Date(now + 9 * 3600000).toISOString().slice(0, 10);
  const people: Member[] = data.users.filter((m) => inScope(m, scope));
  const map = new Map(people.map((m) => [m.id, m]));
  const brands = people.filter((m) => m.role === "brand" && !m.onboarding).length;
  const studios = people.filter((m) => m.role === "studio" && m.memberType !== "freelancer").length;
  const freelancers = people.filter((m) => m.memberType === "freelancer").length;
  const missing = people.filter((m) => m.onboarding).length;
  const waiting = people.filter(
    (m) => m.role === "studio" && m.cover && m.review === "pending",
  );
  const paused = people.filter((m) => !m.active).length;
  const jobs: Row[] = data.summary
    .filter((j: Summary) => map.has(j.brand) && map.has(j.studio))
    .map((j: Summary) => ({
      ...j,
      buyer: map.get(j.brand)!.name,
      supplier: map.get(j.studio)!.name,
      left:
        j.due && ongoing(j)
          ? (Date.parse(j.due) - Date.parse(today)) / 86400000
          : null,
    }));
  const attention = jobs.filter(urgent);
  const past = attention.filter((j) => j.left! < 0).length;
  const inStage = (j: Row, i: number) => stages[i].slice(1).includes(j.status);
  const term = query.toLowerCase().trim();
  const rows = jobs
    .filter(
      (j) =>
        (group === "all" ||
          (group === "active"
            ? ongoing(j)
            : group === "urgent"
              ? urgent(j)
              : inStage(j, +group))) &&
        (/^#\d+$/.test(term)
          ? term === "#" + j.id
          : [j.buyer, j.supplier, displayStage(j.status), "#" + j.id]
              .join(" ")
              .toLowerCase()
              .includes(term)),
    )
    .sort((a, b) =>
      sort === "due"
        ? (a.due || "9999").localeCompare(b.due || "9999") || b.id - a.id
        : b.id - a.id,
    );
  const size = 7;
  const offset =
    Math.min(page, Math.max(0, Math.ceil(rows.length / size) - 1)) * size;
  const pick = (value: string) => {
    filter(value);
    turn(0);
    search("");
    order(value === "urgent" ? "due" : "recent");
    if (window.innerWidth < 780)
      document.getElementById("summary")?.scrollIntoView({ block: "start" });
  };
  const cards = [
    {
      label:
        scope === "qa" ? "QA 회원" : scope === "real" ? "실회원" : "전체 회원",
      number: people.length,
      unit: "명",
      note: `브랜드 ${brands} · 스튜디오 ${studios} · 프리랜서 ${freelancers} · 미등록 ${missing}`,
      icon: Users,
      click: () => members("all"),
    },
    {
      label: "입점 심사 대기",
      number: waiting.length,
      unit: "건",
      note: waiting.length ? "신청서 검토하기" : "대기 중인 신청 없음",
      icon: Store,
      click: review,
    },
    {
      label: "진행 중 프로젝트",
      number: jobs.filter(ongoing).length,
      unit: "건",
      note:
        "전체 " +
        jobs.length +
        "건 중 완료 " +
        jobs.filter((j) => j.status === "완료").length +
        "건",
      icon: FolderKanban,
      click: () => pick("active"),
    },
    {
      label: "납기 주의",
      number: attention.length,
      unit: "건",
      note: "기한 지남 " + past + " · 3일 이내 " + (attention.length - past),
      icon: CalendarClock,
      click: () => pick("urgent"),
    },
  ];
  const inquiries = data.inquiries.filter((q) =>
    [q.company, q.email, q.message]
      .join(" ")
      .toLowerCase()
      .includes(inquiry.trim().toLowerCase()),
  );
  return (
    <>
      <div className="adCards">
        {cards.map(({ label, number, unit, note, icon: Icon, click }) => (
          <button key={label} onClick={click}>
            <div>
              <Icon size={18} />
              {label}
              <ArrowUpRight size={16} />
            </div>
            <b>
              {number}
              <small>{unit}</small>
            </b>
            <span>{note}</span>
          </button>
        ))}
      </div>
      <div className="adGrid">
        <div className="adBox" id="summary">
          <div className="adHead">
            <h3>
              프로젝트 현황 <span>{rows.length}건</span>
            </h3>
            <button
              className="adAction"
              disabled={!rows.length}
              onClick={() => exportRows(rows, today)}
            >
              <Download size={15} />
              CSV 저장
            </button>
          </div>
          <div className="adInputs">
            <label>
              <Search size={17} />
              <input
                type="search"
                aria-label="프로젝트 검색"
                value={query}
                placeholder="의뢰 번호, 브랜드, 스튜디오"
                onChange={(e) => {
                  search(e.target.value);
                  turn(0);
                }}
              />
            </label>
            <select
              aria-label="프로젝트 단계"
              value={group}
              onChange={(e) => {
                filter(e.target.value);
                turn(0);
              }}
            >
              <option value="all">모든 단계</option>
              <option value="active">진행 중</option>
              <option value="urgent">납기 주의</option>
              {stages.map(([name], i) => (
                <option key={i} value={i}>
                  {name}
                </option>
              ))}
            </select>
            <select
              aria-label="정렬 기준"
              value={sort}
              onChange={(e) => {
                order(e.target.value);
                turn(0);
              }}
            >
              <option value="recent">최신순</option>
              <option value="due">납기순</option>
            </select>
          </div>
          <div className="adTable">
            <div className="adLabels">
              <span>의뢰 번호</span>
              <span>브랜드 / 스튜디오</span>
              <span>진행 단계</span>
              <span>확정 납기</span>
            </div>
            {rows.slice(offset, offset + size).map((j) => (
              <div className="adEntry" key={j.id}>
                <div>
                  <b>#{j.id}</b>
                  <small>{map.get(j.brand)?.isQA ? "QA" : "일반"}</small>
                </div>
                <div>
                  {[j.brand, j.studio].map((id) => (
                    <button
                      key={id}
                      title="회원 정보 열기"
                      onClick={() => members("all", id)}
                    >
                      {map.get(id)?.name}
                    </button>
                  ))}
                </div>
                <span
                  className={
                    "adPill " +
                    (j.status === "완료"
                      ? "done"
                      : !ongoing(j)
                        ? "off"
                        : inStage(j, 0)
                          ? "quote"
                          : "")
                  }
                >
                  {displayStage(j.status)}
                </span>
                <div className={urgent(j) ? "adUrgent" : ""}>
                  {j.left !== null && <small>{dueLabel(j.left)}</small>}
                  {j.due || "—"}
                </div>
              </div>
            ))}
          </div>
          {!rows.length && (
            <div className="adEmpty">
              {group === "urgent"
                ? "확정 납기가 지났거나 3일 이내인 진행 건이 없습니다."
                : "조건에 맞는 프로젝트가 없습니다."}
            </div>
          )}
          <div className="adHead adFoot">
            {query || group !== "all" || sort !== "recent" ? (
              <button onClick={() => pick("all")}>
                <X size={14} />
                필터 초기화
              </button>
            ) : (
              <small>참여자 이름을 누르면 회원 정보가 열립니다.</small>
            )}
            <Pager page={page} change={turn} total={rows.length} size={size} />
          </div>
        </div>
        <div className="adSide">
          <div className="adBox">
            <h3>단계별 현황</h3>
            {stages.map(([label], i) => {
              const count = jobs.filter((j) => inStage(j, i)).length;
              return (
                <button
                  className="adStage"
                  aria-pressed={group === String(i)}
                  key={label}
                  onClick={() => pick(group === String(i) ? "all" : String(i))}
                >
                  {label}
                  <progress
                    aria-label={label}
                    value={count}
                    max={jobs.length || 1}
                  />
                  <b>{count}</b>
                </button>
              );
            })}
          </div>
          <div className="adBox">
            <div className="adHead">
              <h3>회원 현황</h3>
              <button onClick={() => members("paused")}>
                구독 중지 {paused}명 <ArrowUpRight size={14} />
              </button>
            </div>
            <div className="adSplit">
              {[
                ["brand", "브랜드", brands],
                ["studio", "스튜디오", studios],
                ["freelancer", "프리랜서", freelancers],
                ["pending", "정보 미등록", missing],
              ].map(([key, label, n]) => (
                <button key={key} onClick={() => members(key)}>
                  {label}
                  <b>{n}명</b>
                </button>
              ))}
            </div>
            <small>
              최근 7일 가입{" "}
              {
                people.filter(
                  (m) => m.joined && m.joined * 1000 >= now - 7 * 86400000,
                ).length
              }
              명 · 가입일 미기록 {people.filter((m) => !m.joined).length}명
            </small>
            <div className="adChannels">
              {Object.entries(channels).map(([k, name]) => {
                const n = people.filter((m) => m.provider === k).length;
                return (
                  n > 0 && (
                    <span key={k}>
                      {name} <b>{n}</b>
                    </span>
                  )
                );
              })}
            </div>
          </div>
        </div>
      </div>
      <div className="adBottom">
        <div className="adBox">
          <div className="adHead">
            <h3>
              <Mail size={17} /> 기업 도입문의
            </h3>
            <small>전체 기준 · 최근 100건</small>
          </div>
          <input
            type="search"
            aria-label="도입문의 검색"
            value={inquiry}
            onChange={(e) => lookup(e.target.value)}
            placeholder="기업명, 이메일, 문의 내용 검색"
          />
          {inquiries.map((q) => (
            <details key={q.id}>
              <summary>
                {q.company} · {q.created} UTC
              </summary>
              <p>{q.email}</p>
              <p>{q.message}</p>
            </details>
          ))}
          {!inquiries.length && (
            <p>
              {inquiry
                ? "일치하는 문의가 없습니다."
                : "접수된 문의가 없습니다."}
            </p>
          )}
        </div>
        <div className="adBox">
          <div className="adHead">
            <h3>
              <History size={17} /> 최근 변경
            </h3>
            <button onClick={audit}>
              전체 이력 <ArrowUpRight size={14} />
            </button>
          </div>
          {data.logs.slice(0, 3).map((l, i) => (
            <p className="adLog" key={i}>
              {l}
            </p>
          ))}
          {!data.logs.length && <p>아직 변경 기록이 없습니다.</p>}
        </div>
      </div>
    </>
  );
}
