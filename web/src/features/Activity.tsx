import { useEffect, useState } from "react";
import { Bell, ChevronLeft, ChevronRight, ArrowRight } from "lucide-react";
import { api } from "../api";
import { won } from "../components/fields";
import { quoteTotal } from "./QuoteWorkflow";

export const todayKorea = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });
export function useActivity(user, page) {
  const [snapshot, set] = useState({
    key: "",
    rows: [] as any[],
    open: [] as any[],
    error: false,
  });
  const id = user?.id;
  const role = user?.role;
  const key = id + ":" + role;
  const enabled =
    user?.active && !user.onboarding && ["brand", "studio"].includes(role);
  const includeOpen = role === "studio" && (page === "studio" || !page);
  useEffect(() => {
    if (!enabled) return;
    let disposed = false,
      loading = false;
    async function refresh() {
      if (loading || document.hidden) return;
      loading = true;
      try {
        const [personal, other] = await Promise.all([
          api("board?view=" + (role === "brand" ? "mine" : "applied")),
          includeOpen ? api("board?view=open") : null,
        ]);
        if (!disposed)
          set({
            key,
            rows: personal.items,
            open: other?.items || [],
            error: false,
          });
      } catch {
        if (!disposed)
          set((prev) =>
            prev.key === key
              ? { ...prev, error: true }
              : { key, rows: [], open: [], error: true },
          );
      } finally {
        loading = false;
      }
    }
    refresh();
    const timer = window.setInterval(refresh, 20000);
    window.addEventListener("focus", refresh);
    return () => {
      disposed = true;
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [enabled, key, role, page, includeOpen]);
  const active = enabled && snapshot.key === key;
  const rows = active ? snapshot.rows : [];
  const open = active ? snapshot.open : [];
  const pending = rows.filter(
    (x) => !x.job && ["모집 중", "모집 마감"].includes(x.status),
  );
  const signals = rows.filter((x) =>
    role === "brand"
      ? pending.includes(x) && x.count > 0
      : ["선정 완료", "미선정", "취소"].includes(x.status),
  );
  return { rows, pending, signals, open, failed: active && snapshot.error };
}
export function Notices({ activity, brand, go }) {
  return (
    <>
      {activity.signals.map((x) => (
        <button
          key={x.id}
          className="line"
          onClick={() => go(brand ? "board" : "applications", x.id)}
        >
          <Bell size={16} />
          <b>{x.title}</b>
          <span>{brand ? "받은 제안 " + x.count + "건" : x.status}</span>
        </button>
      ))}
    </>
  );
}

export function Opportunities({ activity, brand, go, user }) {
  const relevant = activity.open.filter(
    (x) => !x.mine && user.services?.some((s) => s.specialty === x.kind),
  );
  const list = brand
    ? activity.pending
    : relevant.length
      ? relevant
      : activity.open.filter((x) => !x.mine);
  const total = activity.pending.reduce((n, r) => n + (r.count || 0), 0);
  return (
    <div className="briefHub">
      <div className="between">
        <button type="button" onClick={() => go("board")}>
          {brand
            ? "내 공개프로젝트"
            : relevant.length
              ? "내 분야의 공개프로젝트"
              : "지원 가능한 일감 찾기"}{" "}
          <ArrowRight size={15} />
        </button>
        <button
          type="button"
          onClick={() => go(brand ? "board" : "applications")}
        >
          {activity.failed
            ? "다시 확인"
            : brand
              ? `선정 전 ${list.length}건 · 받은 제안 ${total}건`
              : `지원 내역 ${activity.rows.length}건`}
        </button>
      </div>
      {list.slice(0, 3).map((x) => (
        <button
          type="button"
          className="briefLink"
          key={x.id}
          onClick={() => go("board", x.id)}
        >
          <span>{x.title}</span>
          <small>
            {x.status === "모집 중" ? x.deadline + " 마감" : x.status}
          </small>
          <b>{brand ? `제안 ${x.count}건` : won(x.budget)}</b>
        </button>
      ))}
    </div>
  );
}

const iso = (d: Date) => d.toISOString().slice(0, 10);
export function Planner({ jobs, onOpen, brand }) {
  const now = todayKorea();
  const [month, shift] = useState(now.slice(0, 7));
  const [chosen, pick] = useState("");
  const first = new Date(month + "-01T00:00:00Z");
  const size = new Date(
    Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0),
  ).getUTCDate();
  const alive = jobs.filter((j) => !["거절", "철회"].includes(j.status));
  const events = alive
    .flatMap((j) => {
      const quote = j.quotes.at(-1);
      const plan = j.confirmedSchedule;
      return [
        [quote?.sample || j.sample, "테스트"],
        [plan?.shoot, "본 촬영"],
        [plan?.due || quote?.due || j.due, plan ? "확정 납기" : "예정 납기"],
      ]
        .filter(([when]) => when?.startsWith(month))
        .map(([when, name]) => ({ when, name, j }));
    })
    .sort((a, b) => a.when.localeCompare(b.when));
  const settled = alive.filter((j) => j.settlement?.state === "정산 완료");
  const open = alive.filter(
    (j) => j.settlement && j.settlement.state !== "정산 완료",
  );
  const confirmed = alive.filter(
    (j) =>
      j.quotes.length &&
      !j.settlement &&
      !["견적 요청", "견적 검토", "재견적 요청"].includes(j.status),
  );
  const sum = (items) =>
    items.reduce(
      (total, j) =>
        total +
        (j.settlement?.amount ??
          quoteTotal(j.quotes.at(-1)) +
            (j.approvedFees || []).reduce((n, f) => n + f.amount, 0)),
      0,
    );
  const change = (n: number) => {
    first.setUTCMonth(first.getUTCMonth() + n);
    shift(iso(first).slice(0, 7));
    pick("");
  };
  return (
    <details className="planner">
      <summary>
        촬영 일정과 {brand ? "비용" : "매출"} · 미정산 {won(sum(open))}
      </summary>
      <div className="moneySummary">
        {[
          ["진행 중 확정액", confirmed],
          ["미정산", open],
          ["정산 완료", settled],
        ].map(([name, items]) => (
          <div key={String(name)}>
            {name}
            <b>{won(sum(items))}</b>
          </div>
        ))}
      </div>
      <div className="calendarLayout">
        <div>
          <div className="between">
            <button aria-label="이전 달" onClick={() => change(-1)}>
              <ChevronLeft size={17} />
            </button>
            <button onClick={() => pick("")}>{month} · 전체 일정</button>
            <button aria-label="다음 달" onClick={() => change(1)}>
              <ChevronRight size={17} />
            </button>
          </div>
          <div className="workCalendar">
            {Array.from("일월화수목금토").map((x) => (
              <small key={x}>{x}</small>
            ))}
            {Array.from({ length: size }, (_, i) => {
              const when = month + "-" + String(i + 1).padStart(2, "0");
              const count = events.filter((e) => e.when === when).length;
              return (
                <button
                  key={when}
                  style={{ gridColumn: !i ? first.getUTCDay() + 1 : undefined }}
                  aria-label={when + " 일정 " + count + "건"}
                  className={count ? "hasDate" : ""}
                  aria-current={when === now ? "date" : undefined}
                  aria-pressed={chosen === when}
                  onClick={() => pick(chosen === when ? "" : when)}
                >
                  {i + 1}
                </button>
              );
            })}
          </div>
        </div>
        <div className="dayTasks">
          {events
            .filter((e) => !chosen || chosen === e.when)
            .map(({ when, name, j }) => (
              <button key={name + j.id} onClick={() => onOpen(j.id)}>
                <b>{when.slice(5)}</b> {name} · {j.title}
              </button>
            ))}
          {!events.some((e) => !chosen || e.when === chosen) && (
            <p>등록된 일정이 없어요.</p>
          )}
        </div>
      </div>
    </details>
  );
}
