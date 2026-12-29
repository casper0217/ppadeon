import { useState } from "react";
import {
  ArrowRight,
  ChevronRight,
  Plus,
  CircleCheck,
  ArrowLeft,
} from "lucide-react";
import "../styles/shooting-guide.css";
const steps = [
  [
    "촬영 의뢰",
    "의뢰 확인",
    "어떤 사진이 필요한가요?",
    "어떤 촬영을 요청했나요?",
    "제품별로 필요한 컷 수와 원하는 분위기를 정하세요. 참고 사진을 함께 보내면 구도와 색감을 더 정확히 전달할 수 있어요.",
    "브랜드가 원하는 촬영 방식과 수량을 확인하세요. 참고 사진에서 꼭 살릴 요소를 먼저 물어보세요.",
    "제품|코튼 재킷 1종",
    "요청 컷|정면 · 뒷면 · 디테일",
    "outer-0",
  ],
  [
    "견적과 일정",
    "견적 제안",
    "견적에서 무엇을 확인할까요?",
    "비용과 일정을 나눠 제안하세요",
    "샘플비와 본 촬영비, 보정비를 각각 확인하세요. 조율할 내용이 있으면 확정 전에 변경을 요청하세요.",
    "항목별 비용과 샘플 확인일, 최종 납품일을 제안하세요. 확정 후 상품 전달 방법을 안내하세요.",
    "비용 항목|샘플 · 본 촬영 · 보정",
    "일정|샘플 5일 → 납품 12일",
    "bag-2",
  ],
  [
    "샘플 확인",
    "샘플 제출",
    "본 촬영 전에 한 컷부터",
    "대표 상품으로 기준을 정하세요",
    "제품의 실제 색상과 사진을 비교하고, 조명과 구도를 확인하세요. 샘플을 승인해야 본 촬영을 시작할 수 있어요.",
    "대표 상품을 먼저 촬영해 조명과 구도를 제안하세요. 브랜드가 샘플을 승인한 뒤 본 촬영을 시작하세요.",
    "확인 포인트|원단 색감 · 질감",
    "피드백|그림자를 조금 연하게",
    "top-4",
  ],
  [
    "본 촬영과 납품",
    "본 촬영과 납품",
    "요청한 컷이 모두 도착했나요?",
    "승인된 샘플에 맞춰 촬영하세요",
    "스튜디오가 제출한 사진을 제품별로 열어 보세요. 요청한 방향과 수량에 맞게 납품됐는지 먼저 확인하세요.",
    "승인된 조명과 구도를 유지하고 편집한 사진을 제품별, 컷별로 제출하세요.",
    "촬영 유형|모델 착용컷",
    "제출 사진|정면 · 측면 · 뒷면",
    "dress-1",
  ],
  [
    "검수와 승인",
    "수정과 완료",
    "마음에 드는 컷부터 승인하세요",
    "수정이 필요한 컷만 다시 제출하세요",
    "수정할 컷에는 위치와 원하는 변화를 구체적으로 적어 주세요. 수정본을 확인한 뒤 승인된 사진을 내려받으세요.",
    "반려된 컷의 사유를 확인하고 해당 사진만 수정해 다시 제출하세요. 모든 컷의 승인 여부를 확인하세요.",
    "승인 완료|정면 · 뒷면",
    "수정 요청|측면의 소매 주름 정리",
    "outer-2",
  ],
];
const terms = [
  ["누끼컷", "배경을 지워 상품의 형태가 또렷하게 보이는 사진", "top-0"],
  ["모델컷", "착용했을 때의 핏과 기장을 보여주는 사진", "outer-3"],
  ["제품컷", "한 제품의 모양과 색상을 중심으로 담은 사진", "bag-0"],
  ["연출컷", "제품과 소품을 함께 배치해 분위기를 담은 사진", "bag-7"],
];
const tasks = [
  [
    "상품 종류와 수량 정하기",
    "상품별로 필요한 컷 정리하기",
    "참고 사진과 보정 요청 준비하기",
    "희망 납품일과 예산 확인하기",
  ],
  [
    "제품과 요청 컷 대조하기",
    "촬영 일정과 견적 확인하기",
    "제품 수령 상태 확인하기",
    "샘플 승인 여부 확인하기",
  ],
];
const faq = [
  [
    "촬영 비용은 어떻게 정해지나요?",
    "스튜디오가 의뢰 내용을 바탕으로 항목별 비용을 제안해요. 상품 수량과 컷 수, 필요한 보정 범위를 미리 알려 주세요.",
  ],
  [
    "상품은 언제 보내나요?",
    "견적과 일정을 확정한 뒤 스튜디오와 수령 주소, 발송일, 반송 방법을 확인하고 보내 주세요.",
  ],
  [
    "샘플이 마음에 들지 않으면 어떻게 하나요?",
    "승인 전에 조명이나 구도 등 원하는 변경 사항을 알려 주세요. 승인된 샘플이 본 촬영의 기준이 됩니다.",
  ],
  [
    "일부 사진만 수정할 수 있나요?",
    "네. 수정할 컷에만 반려 사유를 남기면 스튜디오가 해당 사진을 다시 제출하고, 수정된 컷만 검수할 수 있어요.",
  ],
];
export default function ShootingGuide({
  studio,
  begin,
  openStudio,
}: {
  studio: boolean;
  begin: () => void;
  openStudio: () => void;
}) {
  const [role, choose] = useState(studio ? 1 : 0),
    [step, pick] = useState(0);
  const [done, mark] = useState<string[]>([]);
  const current = steps[step],
    count = tasks[role].filter((t) => done.includes(t)).length;
  return (
    <div className="shootingGuide">
      <div className="gheading">
        <div>
          <small>PPADEON　/　GUIDE</small>
          <h1>촬영 이용 가이드</h1>
        </div>
        <div className="groles">
          {["브랜드 고객", "스튜디오"].map((r, i) => (
            <button key={r} aria-pressed={role === i} onClick={() => choose(i)}>
              {r}
            </button>
          ))}
        </div>
      </div>
      <div className="gflow">
        <div className="gnav" role="group" aria-label="촬영 단계">
          {steps.map((s, i) => (
            <button
              key={s[0]}
              aria-pressed={i === step}
              onClick={() => pick(i)}
            >
              <span>0{i + 1}</span>
              <b>{s[role]}</b>
              <strong>
                {["의뢰", "견적", "샘플", "본 촬영", role ? "수정" : "검수"][i]}
              </strong>
              <ChevronRight size={17} />
            </button>
          ))}
        </div>
        <div className="gstage" aria-live="polite">
          <div className="gphoto">
            <img src={"/photos/samples/" + current[8] + ".webp"} alt="" />
            <span>촬영 예시</span>
          </div>
          <div className="gtxt">
            <small>STEP 0{step + 1}　/　05</small>
            <h2>{current[2 + role]}</h2>
            <p>{current[4 + role]}</p>
            <dl>
              {current.slice(6, 8).map((d) => {
                const [key, v] = d.split("|");
                return (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{v}</dd>
                  </div>
                );
              })}
            </dl>
            <div className="gadvance">
              {step > 0 && (
                <button onClick={() => pick(step - 1)}>
                  <ArrowLeft size={16} />
                  이전
                </button>
              )}
              {step < 4 ? (
                <button onClick={() => pick(step + 1)}>
                  다음 단계 <ArrowRight size={16} />
                </button>
              ) : (
                <button onClick={() => pick(0)}>처음부터 보기</button>
              )}
            </div>
          </div>
        </div>
      </div>
      <div className="gterms">
        <h2>사진으로 보는 촬영 용어</h2>
        <div>
          {terms.map(([t, d, id]) => (
            <div key={t}>
              <img src={"/photos/samples/" + id + ".webp"} alt={t + " 예시"} />
              <h3>{t}</h3>
              <p>{d}</p>
            </div>
          ))}
        </div>
      </div>
      <div className="glower">
        <div className="gcheck">
          <h2>
            촬영 준비 체크리스트 <span aria-live="polite">{count} / 4</span>
          </h2>
          <progress value={count} max="4" />
          {tasks[role].map((t) => (
            <label key={t}>
              <input
                type="checkbox"
                checked={done.includes(t)}
                onChange={() =>
                  mark(
                    done.includes(t)
                      ? done.filter((x) => x !== t)
                      : [...done, t],
                  )
                }
              />

              {t}
            </label>
          ))}
          {count === 4 && (
            <p>
              <CircleCheck size={16} /> 준비가 끝났어요!
            </p>
          )}
        </div>
        <div className="gfaq">
          <h2>자주 묻는 질문</h2>
          {faq.map(([q, a]) => (
            <details key={q}>
              <summary>
                {q}
                <Plus size={18} />
              </summary>
              <p>{a}</p>
            </details>
          ))}
        </div>
      </div>
      <div className="gend">
        <h2>
          {role
            ? "스튜디오에서 촬영을 시작해 보세요"
            : "어떤 상품을 촬영할까요?"}
        </h2>
        <button onClick={role ? openStudio : begin}>
          {role
            ? studio
              ? "내 프로젝트"
              : "스튜디오 둘러보기"
            : "촬영 의뢰하기"}
          <ArrowRight size={18} />
        </button>
      </div>
    </div>
  );
}
