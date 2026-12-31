import { useState } from "react";
import {
  SlidersHorizontal,
  X,
  ChevronsLeftRight,
} from "lucide-react";
import { photo } from "../components/fields";
import "../styles/magazine.css";

const labels = [
  "화보 배너",
  "렌즈 회전",
  "뷰파인더",
  "색감 비교",
  "신규 입점 스튜디오",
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
