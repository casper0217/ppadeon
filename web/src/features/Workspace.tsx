import { displayStage } from "../components/fields";
import { Planner, todayKorea } from "./Activity";
import { useState } from "react";
import {
  ArrowRight,
  Camera,
  ClipboardCheck,
  FileText,
  Images,
  PackageCheck,
  Plus,
  RefreshCw,
  Store,
  ChevronRight,
} from "lucide-react";

type Job = {
  id: number;
  title: string;
  studio: string;
  brand: string;
  status: string;
  due: string;
  quotes: { due: string }[];
  workflowVersion?: number;
  confirmedSchedule?: { due: string };
  settlement?: { state: string };
  returnState: string;
  deliveries?: unknown[];
};
type Props = {
  brand: boolean;
  freelancer?: boolean;
  name: string;
  jobs: Job[];
  hasProfile: boolean;
  review?: string;
  onCreate: () => void;
  onOpen: (id: number) => void;
  onRefresh: () => void;
  controls: React.ReactNode;
  chatButton: (j: Job) => React.ReactNode;
};
const groups = [
  ["견적 요청", "재견적 요청", "견적 검토"],
  ["제품 전달 대기", "제품 수령 대기", "샘플 촬영", "샘플 수정", "샘플 검토"],
  [
    "샘플 승인",
    "일정 검토",
    "일정 확정",
    "본 촬영",
    "납품 검수",
    "수정 요청",
    "수정비 협의",
    "수정비 검토",
  ],
  ["완료"],
];
const icons = [FileText, Camera, ClipboardCheck, PackageCheck];
const actions: Record<string, [string, string]> = {
  "견적 요청": ["", "견적 작성"],
  "재견적 요청": ["", "견적 변경"],
  "견적 검토": ["견적 확인", ""],
  "제품 전달 대기": ["제품 발송", ""],
  "제품 수령 대기": ["", "수령 확인"],
  "샘플 촬영": ["", "테스트 촬영본 제출"],
  "샘플 수정": ["", "테스트 촬영본 재제출"],
  "샘플 검토": ["테스트 촬영본 검수", ""],
  "샘플 승인": ["", "본 촬영 시작"],
  "일정 검토": ["일정 확인", ""],
  "일정 확정": ["", "본 촬영 시작"],
  "수정비 협의": ["", "수정비 제안"],
  "수정비 검토": ["수정비 확인", ""],
  "본 촬영": ["", "결과물 제출"],
  "납품 검수": ["컷별 판정", ""],
  "수정 요청": ["", "수정본 제출"],
};
export function nextJob(j: Job, brand: boolean) {
  if (j.deliveries?.length && j.status === "납품 검수" && brand)
    return "ZIP 검수";
  if (j.status === "샘플 승인" && j.workflowVersion === 2 && !brand)
    return "본 촬영 일정 제안";
  if (j.status === "완료") {
    if (brand && j.settlement?.state === "정산 대기") return "정산 기록";
    if (!brand && j.settlement?.state === "입금 확인 대기") return "입금 확인";
    if (brand && j.returnState === "반환 발송") return "반환 확인";
    if (!brand && j.returnState === "반환 대기") return "제품 반환";
  }
  return actions[j.status]?.[brand ? 0 : 1] || "";
}
const due = (j: Job) =>
  j.confirmedSchedule?.due || j.quotes.at(-1)?.due || j.due;
export default function Workspace({
  brand,
  freelancer,
  name,
  jobs,
  hasProfile,
  review,
  onCreate,
  onOpen,
  onRefresh,
  controls,
  chatButton,
}: Props) {
  const [tab, choose] = useState(-1);
  const [query, search] = useState("");
  const today = todayKorea();
  const pending = !brand && (review === "pending" || review === "returned");
  const labels = brand
    ? ["견적 협의", "제품 전달 · 테스트", "본 촬영 · 검수", "납품 · 정산"]
    : ["견적 관리", "제품 수령 · 테스트", "본 촬영 · 납품", "납품 · 정산"];
  const rows = jobs
    .filter((j) =>
      [j.title, brand ? j.studio : j.brand, "#" + j.id]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    )
    .filter(
      (j) =>
        tab === -1 ||
        (tab === -2 ? !!nextJob(j, brand) : groups[tab].includes(j.status)),
    )
    .sort(
      (a, b) =>
        Number(!!nextJob(b, brand)) - Number(!!nextJob(a, brand)) ||
        due(a).localeCompare(due(b)),
    );
  const count = jobs.filter((j) => nextJob(j, brand)).length;
  return (
    <section className={"workspace " + (brand ? "buyer" : "supplier")}>
      <div className="between">
        <div>
          <small>
            {brand ? "브랜드" : freelancer ? "프리랜서" : "스튜디오"}　/　{name}
          </small>
          <h2>{brand ? "내 프로젝트" : "작업 관리"}</h2>
        </div>
        <button className="primary" onClick={onCreate}>
          {brand ? <Plus size={18} /> : <Store size={18} />}
          {brand
            ? "새 촬영 의뢰"
            : freelancer
              ? "프리랜서 정보"
              : hasProfile
                ? "입점 정보 관리"
                : "스튜디오 입점 등록"}
        </button>
      </div>
      <div className="stats">
        {labels.map((l, i) => {
          const Icon = icons[i];
          return (
            <button
              key={i}
              aria-pressed={tab === i}
              onClick={() => choose(tab === i ? -1 : i)}
            >
              <Icon size={21} />
              <span>{l}</span>
              <b>{jobs.filter((j) => groups[i].includes(j.status)).length}</b>
            </button>
          );
        })}
      </div>
      {controls}
      {!!jobs.length && (
        <>
          <Planner jobs={jobs} brand={brand} onOpen={onOpen} />
          <input
            type="search"
            aria-label="프로젝트 검색"
            placeholder="프로젝트명, 거래처, 의뢰 번호 검색"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
        </>
      )}
      <div className="queue between">
        <button aria-pressed={tab === -1} onClick={() => choose(-1)}>
          전체 {jobs.length}
        </button>
        <button aria-pressed={tab === -2} onClick={() => choose(-2)}>
          내가 처리할 일 {count}
        </button>
        <button aria-label="목록 새로고침" onClick={onRefresh}>
          <RefreshCw size={18} />
        </button>
      </div>
      {tab >= 0 && (
        <p>
          {labels[tab]} · {rows.length}건
        </p>
      )}
      {rows.map((j) => (
        <div className="projectEntry" key={j.id}>
          <button className="project line" onClick={() => onOpen(j.id)}>
            <b>
              {j.title}
              {j.confirmedSchedule &&
                !["완료", "거절", "철회"].includes(j.status) &&
                Date.parse(due(j)) - Date.parse(today) <= 3 * 86400000 && (
                  <small className="dueFlag">
                    {due(j) < today
                      ? "납기 지남"
                      : due(j) === today
                        ? "오늘 납기"
                        : "납기 임박"}
                  </small>
                )}
            </b>
            <span>{brand ? j.studio : j.brand}</span>
            <span>
              {!j.quotes.length
                ? "희망"
                : groups[0].includes(j.status)
                  ? "제안"
                  : j.workflowVersion === 2 && !j.confirmedSchedule
                    ? "예정"
                    : "합의"}{" "}
              납기 {due(j)}
            </span>
            <em>{j.settlement?.state || displayStage(j.status)}</em>
            {nextJob(j, brand) && <strong>{nextJob(j, brand)}</strong>}
            <ChevronRight size={18} />
          </button>
          {chatButton(j)}
        </div>
      ))}
      {!rows.length && (
        <div className="no-work">
          {brand ? <Images /> : <Camera />}
          <h3>
            {jobs.length
              ? "해당 조건의 프로젝트 없음"
              : brand
                ? "첫 제품 촬영 의뢰"
                : pending
                  ? review === "pending"
                    ? "입점 심사 중"
                    : "입점 정보 보완 필요"
                  : hasProfile
                    ? "새 의뢰 대기 중"
                    : freelancer
                      ? "프리랜서 등록 준비"
                      : "스튜디오 입점 준비"}
          </h3>
          <p>
            {jobs.length
              ? "전체 프로젝트를 확인하세요."
              : brand
                ? "품목과 일정, 예산을 입력하고 스튜디오나 프리랜서에게 견적을 요청하세요."
                : pending
                  ? "승인 후 프로필이 공개되고 직접 의뢰와 공개 의뢰 지원이 가능합니다."
                  : hasProfile
                    ? "의뢰가 들어오면 여기서 견적과 일정을 제안할 수 있습니다."
                    : "활동명과 전문 분야, 서비스 금액, 소개글과 포트폴리오를 등록하세요."}
          </p>
          <button
            onClick={
              jobs.length
                ? () => {
                    choose(-1);
                    search("");
                  }
                : onCreate
            }
          >
            {jobs.length
              ? "전체 보기"
              : brand
                ? "의뢰서 작성"
                : hasProfile
                  ? "소개 수정"
                  : freelancer
                    ? "프리랜서 등록 시작"
                    : "입점 등록 시작"}
            <ArrowRight size={16} />
          </button>
        </div>
      )}
    </section>
  );
}
