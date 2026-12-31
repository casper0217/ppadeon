import { useState } from "react";
import { photo } from "../components/fields";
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
    "원하는 스튜디오가 있으면 직접 의뢰하세요. 여러 곳의 견적과 일정을 비교하려면 공개프로젝트에 품목, 컷 수, 예산과 마감일을 적어 주세요.",
    "직접 받은 의뢰는 작업 관리에서 확인하세요. 공개프로젝트에서는 희망 조건을 보고 금액, 일정, 포함 비용을 적어 지원할 수 있어요.",
    "제품|인디고 데님 재킷 1종",
    "요청 컷|앞면 · 뒷면 · 디테일 · 연출 · 배너",
    "M08_01_main",
    "앞면",
  ],
  [
    "견적과 일정",
    "견적 제안",
    "견적에서 무엇을 확인할까요?",
    "비용과 일정을 나눠 제안하세요",
    "테스트 촬영비와 본 촬영비, 보정비를 각각 확인하세요. 조율할 내용이 있으면 확정 전에 변경을 요청하세요.",
    "항목별 비용과 테스트 촬영일, 최종 납품일을 제안하세요. 확정 후 상품 전달 방법을 안내하세요.",
    "견적 범위|테스트 1컷 포함 총 5컷 · 보정 포함",
    "일정|테스트 촬영 5일 → 납품 12일",
    "M08_02_alternate",
    "뒷면",
  ],
  [
    "테스트 촬영본 확인",
    "테스트 촬영본 제출",
    "본 촬영 전에 한 컷부터",
    "대표 상품으로 기준을 정하세요",
    "제품의 실제 색상과 사진을 비교하고, 조명과 구도를 확인하세요. 테스트 촬영본을 승인해야 본 촬영을 시작할 수 있어요.",
    "대표 상품을 먼저 촬영해 조명과 구도를 제안하세요. 테스트 촬영본이 승인되면 본 촬영일과 납기를 제안하고 확정을 기다리세요.",
    "확인 포인트|데님 색감 · 봉제선 · 단추",
    "피드백|단추의 반사광을 조금 줄여 주세요.",
    "M08_03_detail",
    "단추와 봉제선",
  ],
  [
    "본 촬영과 납품",
    "본 촬영과 납품",
    "요청한 컷이 모두 도착했나요?",
    "본 촬영일과 최종 납기를 합의하세요",
    "스튜디오가 제출한 사진을 제품별로 열어 보세요. 요청한 방향과 수량에 맞게 납품됐는지 먼저 확인하세요.",
    "승인된 조명과 구도를 유지하고 편집한 사진을 제품별, 컷별로 제출하세요.",
    "연출 요청|소매를 접어 원단의 질감 살리기",
    "납품 수량|세로 사진 4장 · 가로 배너 1장",
    "M08_04_styled",
    "연출컷",
  ],
  [
    "검수와 승인",
    "수정과 완료",
    "마음에 드는 컷부터 승인하세요",
    "수정이 필요한 컷만 다시 제출하세요",
    "수정할 컷에는 위치와 원하는 변화를 구체적으로 적어 주세요. 수정본을 확인한 뒤 승인된 사진을 내려받으세요.",
    "반려된 컷의 사유를 확인하고 해당 사진만 수정해 다시 제출하세요. 모든 컷의 승인 여부를 확인하세요.",
    "승인 완료|앞면 · 뒷면 · 디테일 · 연출",
    "수정 요청|배너 오른쪽에 문구를 넣을 여백을 남겨 주세요.",
    "M08_05_campaign",
    "가로 배너",
  ],
];
const terms = [
  [
    "바닥컷",
    "제품을 평평하게 펼쳐 바로 위에서 찍은 사진",
    "W03_01_main",
    "마루에 펼친 세이지색 니트",
  ],
  [
    "디테일컷",
    "소재의 질감이나 마감이 보이도록 가까이 찍은 사진",
    "W05_03_detail",
    "니트의 짜임과 단추",
  ],
  [
    "옷걸이컷",
    "옷걸이에 걸어 어깨선과 전체 실루엣을 보여 주는 사진",
    "O01_01_main",
    "옷걸이에 건 올리브색 항공 점퍼",
  ],
  [
    "연출컷",
    "소품이나 배경을 활용해 분위기를 살린 사진",
    "M06_04_styled",
    "의자에 걸친 카고 팬츠",
  ],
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
    "테스트 촬영 승인 여부 확인하기",
  ],
];
const faq = [
  [
    "고스트컷과 모델컷은 언제 요청하나요?",
    "마네킹 없이 입은 듯한 입체감을 보여 주려면 고스트컷을, 사람이 입었을 때의 핏과 기장을 보여 주려면 모델컷을 요청하세요.",
  ],
  [
    "공개프로젝트에 지원하면 누가 제안을 볼 수 있나요?",
    "제안은 공개프로젝트를 올린 브랜드와 작성한 지원자만 볼 수 있어요. 브랜드가 한 팀을 선정하면 두 업체의 프로젝트 채팅이 열려요. 최종 견적과 일정은 프로젝트에서 확정해요.",
  ],
  [
    "촬영 비용은 어떻게 정해지나요?",
    "스튜디오가 의뢰 내용을 바탕으로 항목별 비용을 제안해요. 상품 수량과 컷 수, 필요한 보정 범위를 미리 알려 주세요.",
  ],
  [
    "상품은 언제 보내나요?",
    "견적과 일정을 확정한 뒤 스튜디오와 수령 주소, 발송일, 반송 방법을 확인하고 보내 주세요.",
  ],
  [
    "테스트 촬영본이 마음에 들지 않으면 어떻게 하나요?",
    "승인 전에 조명이나 구도 등 원하는 변경 사항을 알려 주세요. 승인된 테스트 촬영본이 본 촬영의 기준이 됩니다.",
  ],
  [
    "수정비는 언제 발생하나요?",
    "작업본은 첫 수정이 무료예요. 여러 컷을 함께 반려해도 한 회로 계산해요. 두 번째부터는 스튜디오가 제안한 비용을 승인한 뒤 진행하고, 최종 납품 후 지급과 입금을 각각 기록해요.",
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
                {["의뢰", "견적", "테스트", "본 촬영", role ? "수정" : "검수"][i]}
              </strong>
              <ChevronRight size={17} />
            </button>
          ))}
        </div>
        <div className="gstage" aria-live="polite">
          <div className="gphoto" data-wide={current[8].endsWith("_campaign")}>
            <img
              src={photo(current[8])}
              alt={"인디고 데님 재킷 " + current[9]}
            />
            <span>{current[9]} · AI 예시</span>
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
          {terms.map(([t, d, id, subject]) => (
            <div key={t}>
              <img src={photo(id)} alt={t + " 예시 · " + subject} />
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
        <button onClick={role || studio ? openStudio : begin}>
          {role || studio ? "공개프로젝트 보기" : "촬영 의뢰하기"}
          <ArrowRight size={18} />
        </button>
      </div>
    </div>
  );
}
