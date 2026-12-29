import { useState } from "react";
import {
  SlidersHorizontal,
  X,
  ArrowUpRight,
  ChevronsLeftRight,
} from "lucide-react";
import { photo } from "../components/fields";
import "../styles/magazine.css";

const labels = [
  "화보 배너",
  "렌즈 회전",
  "뷰파인더",
  "색감 비교",
  "매거진 포트폴리오",
];
export function Options({ options, setOptions }) {
  const [open, toggle] = useState(false);
  return (
    <aside className="switches">
      {open && (
        <div>
          {labels.map((label, i) => (
            <label key={label}>
              {label}
              <input
                type="checkbox"
                checked={options[i]}
                onChange={() =>
                  setOptions(options.map((v, j) => (i === j ? !v : v)))
                }
              />
            </label>
          ))}
        </div>
      )}
      <button onClick={() => toggle(!open)} aria-expanded={open}>
        {open ? <X size={16} /> : <SlidersHorizontal size={16} />} 시안 설정
      </button>
    </aside>
  );
}
export function Compare() {
  const [value, set] = useState(47);
  return (
    <section className="compare">
      <div>
        <small>POST PRODUCTION</small>
        <h2>
          색감이 바꾸는
          <br />한 컷의 분위기
        </h2>
        <p>가운데 핸들을 움직여 색감을 비교해 보세요.</p>
        <small>동일 사진을 활용한 보정 시뮬레이션</small>
      </div>
      <div className="wipe">
        <img src={photo("O03_05_campaign")} alt="오렌지색 하이킹 재킷" />
        <img
          src={photo("O03_05_campaign")}
          alt=""
          style={{
            clipPath: "inset(0 " + (100 - value) + "% 0 0)",
            filter: "hue-rotate(19deg) saturate(.82) brightness(.95) contrast(.93)",
          }}
        />
        <b>BEFORE</b>
        <b>AFTER</b>
        <span style={{ left: value + "%" }}>
          <ChevronsLeftRight />
        </span>
        <input
          type="range"
          aria-label="보정 전후 비교"
          value={value}
          onChange={(e) => set(+e.target.value)}
        />
      </div>
    </section>
  );
}
const shots = [
  ["W08_04_styled", "스웨이드 재킷"],
  ["A02_03_detail", "가죽 버킷백 디테일"],
  ["A07_04_styled", "크림 스니커즈"],
  ["P01_05_campaign", "새틴 파자마"],
] as const;
export function Editorial({ go }) {
  const [selected, pick] = useState(0);
  return (
    <>
      <section>
        <div className="between">
          <h2>촬영 포트폴리오</h2>
          <small>SELECTED WORKS</small>
        </div>
        <div className="works">
          {shots.map(([id, title], i) => (
            <button
              key={id}
              onClick={(e) => {
                pick(i);
                e.currentTarget
                  .closest("section")
                  ?.querySelector("dialog")
                  ?.showModal();
              }}
            >
              <img src={photo(id)} alt={title} />
              <span>
                0{i + 1}　{title} <ArrowUpRight size={18} />
              </span>
            </button>
          ))}
        </div>
        <dialog className="print" onClick={(e) => e.currentTarget.close()}>
          <button aria-label="닫기">
            <X />
          </button>
          <img src={photo(shots[selected][0])} alt={shots[selected][1]} />
        </dialog>
      </section>
      <section className="steps">
        <div className="between">
          <h2>촬영 진행 순서</h2>
          <button onClick={() => go("guide")}>
            이용 가이드 <ArrowUpRight size={16} />
          </button>
        </div>
        <ol>
          {[
            "촬영 의뢰",
            "견적·일정 확정",
            "샘플 승인",
            "본 촬영·검수",
            "최종 납품",
          ].map((t, i) => (
            <li key={t}>
              <small>0{i + 1}</small>
              {t}
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
