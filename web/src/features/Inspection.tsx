import { useState } from "react";
import { Download, ZoomIn, CheckCircle2 } from "lucide-react";

type Version = { photo: string; result: string; note?: string };
type Review = {
  job: {
    files: Version[][];
    cuts: string[];
    status: string;
    criteria: string;
    samples: Version[];
  };
  brand: boolean;
  reviewEnabled: boolean;
  view: (url: string) => void;
  decide: (i: number, approve: boolean, note: string) => void;
};

export default function Inspection({
  job,
  brand,
  reviewEnabled,
  view,
  decide,
}: Review) {
  const latest = job.files.map((a) => a.at(-1)!);
  const next = latest.findIndex((f) => f.result === "대기");
  const [index, choose] = useState(next < 0 ? 0 : next);
  const [compare, mode] = useState("sample");
  const versions = job.files[index],
    file = latest[index];
  const old = versions.at(-2);
  const sample = job.samples.at(-1);
  const prior = compare === "old" && old ? old : sample;
  const approved = latest.filter((f) => f.result === "승인").length;
  const picture = (f: Version, title: string) => (
    <button
      type="button"
      className="comparisonPhoto"
      onClick={() => view(f.photo)}
    >
      <img src={f.photo} alt={title} />
      <span>
        {title}
        <ZoomIn size={16} />
      </span>
    </button>
  );
  return (
    <div className="panel review">
      <div className="between">
        <h3>컷별 검수</h3>
        <b>
          승인 {approved} / {latest.length}
        </b>
      </div>
      <progress value={approved} max={latest.length} />
      <div className="thumbs">
        {latest.map((v, i) => (
          <button key={i} onClick={() => choose(i)} aria-pressed={index === i}>
            <img loading="lazy" src={v.photo} alt="" />
            <span>
              {job.cuts[i]}
              <small>
                {v.result} · v{job.files[i].length}
              </small>
            </span>
          </button>
        ))}
      </div>
      <div className="between">
        <h4>{job.cuts[index]}</h4>
        {old && (
          <select
            aria-label="비교 대상"
            value={compare}
            onChange={(e) => mode(e.target.value)}
          >
            <option value="sample">승인 테스트 촬영본 비교</option>
            <option value="old">직전 버전 비교</option>
          </select>
        )}
      </div>
      <div className="compare">
        {prior && picture(prior, prior === sample ? "승인 테스트 촬영본" : "이전 버전")}
        {picture(file, "제출본 v" + versions.length)}
      </div>
      <p>
        <b>촬영 가이드</b>
        <br />
        {job.criteria}
      </p>
      {file.note && <p className="warn">{file.note}</p>}
      {brand && job.status === "납품 검수" && file.result === "대기" && (
        <form
          key={index}
          onSubmit={(e) => {
            e.preventDefault();
            if (!reviewEnabled) return;
            decide(
              index,
              false,
              String(new FormData(e.currentTarget).get("note")),
            );
          }}
        >
          {!reviewEnabled && (
            <p className="warn">구독 복구 후 이 컷을 검수할 수 있습니다.</p>
          )}
          <label>
            반려 사유
            <input
              name="note"
              placeholder="수정할 위치와 원하는 결과를 입력하세요."
              maxLength={500}
              required
              disabled={!reviewEnabled}
            />
          </label>
          <div className="actions">
            <button
              className="primary"
              type="button"
              disabled={!reviewEnabled}
              onClick={() => decide(index, true, "")}
            >
              <CheckCircle2 size={18} />이 컷 승인
            </button>
            <button disabled={!reviewEnabled}>반려</button>
          </div>
        </form>
      )}
      {old && (
        <details>
          <summary>이전 제출 이력</summary>
          {versions.slice(0, -1).map((v, n) => (
            <p key={n}>
              <button onClick={() => view(v.photo)}>v{n + 1} 확대</button>　
              {v.note}
            </p>
          ))}
        </details>
      )}
      {approved > 0 && (
        <details open={job.status === "완료"}>
          <summary>승인 파일 {approved}개</summary>
          {latest.map(
            (v, i) =>
              v.result === "승인" && (
                <div className="line" key={i}>
                  {job.cuts[i]}
                  <a href={v.photo} download>
                    <Download size={15} /> 승인본 다운로드
                  </a>
                </div>
              ),
          )}
        </details>
      )}
    </div>
  );
}
