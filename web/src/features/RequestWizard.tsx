import { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Plus,
  Trash2,
  Check,
  CalendarDays,
  Send,
} from "lucide-react";
import {
  ServicePrices,
  startingPrice,
  type StudioPrices,
} from "../components/ServicePrices";

import { categoriesOf } from "../components/studio";
import { won } from "../components/fields";
import { scheduleOf, type WorkDays } from "../components/schedule";
import { priceOf, REQUEST_LIMIT, type Quote } from "./Estimate";

type View = { label: string; count: number };
type Product = { name: string; views: View[] };
type Studio = StudioPrices &
  WorkDays & {
    id: number;
    name: string;
    cover: string;
    category: string;
    categories?: string[];
    city: string;
    quote?: Quote;
  };
type Props = {
  studios: Studio[];
  picked?: Studio;
  templates: { id: number; title: string; criteria: string }[];
  send: (draft: object) => void;
};
const product = (): Product => ({
  name: "",
  views: [
    { label: "정면", count: 1 },
    { label: "후면", count: 1 },
  ],
});
/** 신청서에서 고른 수량과 각도로 제품과 컷을 미리 채운다. */
function quoted({ kind, per, items, angles, names }: Quote): Product[] {
  const size = Math.min(items, Math.floor(REQUEST_LIMIT / per));
  const used = new Set<string>();
  const lines = names.split("\n").map((line) => line.trim().slice(0, 60));
  return Array.from({ length: size }, (_, i) => {
    let name = lines[i] || `${kind} ${i + 1}`;
    if (used.has(name.toLowerCase())) name = `${name.slice(0, 54)} (${i + 1})`;
    used.add(name.toLowerCase());
    return { name, views: angles.map((label) => ({ label, count: 1 })) };
  });
}
/** 의뢰 항목에 따로 칸이 없는 옵션은 전달 사항으로 적는다. */
const details = (studio, quote: Quote) =>
  [
    `컷 상품: ${quote.service}`,
    `촬영 분류: ${quote.kind}`,
    `배경: ${quote.background} / 비율: ${quote.ratio}`,
    `납품 파일형식: ${quote.format} / 보정: ${quote.retouch}`,
    `테스트 촬영: ${quote.test}컷`,
    ...(priceOf(studio, quote)?.addons || []).map(
      (row) => `추가: ${row.label} ${row.count}컷`,
    ),
    quote.rush && "급행 작업 희망(비용 협의)",
    quote.tax && "세금계산서 발행 요청",
    quote.link.trim() && `참고 이미지: ${quote.link.trim()}`,
    quote.note.trim() && `요청사항: ${quote.note.trim()}`,
  ]
    .filter(Boolean)
    .join("\n");
const dates = { sample: "샘플 제출일", shoot: "본 촬영일", due: "최종 납기" };
const steps = ["제품과 컷", "일정과 예산", "최종 확인"];
export default function RequestWizard({
  studios,
  picked,
  templates,
  send,
}: Props) {
  const quote = picked?.quote;
  const plan = picked && quote?.shoot ? scheduleOf(picked, quote.shoot) : [];
  const planned = (id: string) => plan.find((s) => s.id === id)?.date || "";
  // 신청서를 모두 채워 왔으면 최종 확인부터 보여 준다.
  const [step, setStep] = useState(plan.length ? 2 : 0);
  const price = quote && priceOf(picked, quote);
  const [draft, set] = useState({
    studio: String(picked?.id || ""),
    title: quote ? `${quote.service} 촬영 · ${quote.kind}` : "",
    sample: planned("test"),
    shoot: quote?.shoot || "",
    due: quote?.due || planned("deliver"),
    budget: price ? `모의 견적 ${won(price.total)}` : "",
    criteria: quote ? details(picked, quote) : "",
    returnItem: !!quote?.returnItem,
  });
  const [products, update] = useState<Product[]>(
    quote ? quoted(quote) : [product()],
  );
  const [requestId] = useState(() =>
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
      byte.toString(16).padStart(2, "0"),
    ).join(""),
  );
  const [error, setError] = useState("");
  const chosen = studios.find((a) => a.id === Number(draft.studio));
  const count = products.reduce(
    (sum, item) => sum + item.views.reduce((n, v) => n + v.count, 0),
    0,
  );
  const change = (i: number, changed: Partial<Product>) =>
    update(products.map((p, k) => (i === k ? { ...p, ...changed } : p)));
  function next(target: number) {
    document.querySelector(".modal")?.scrollTo(0, 0);
    setError("");
    setStep(target);
  }
  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!chosen) {
      next(0);
      setError("스튜디오를 선택하세요.");
      return;
    }
    if (step === 0) {
      if (
        !draft.title.trim() ||
        products.some(
          (p) => !p.name.trim() || p.views.some((v) => !v.label.trim()),
        )
      )
        return setError("공백만 입력한 항목을 확인하세요.");
      if (count > 30)
        return setError("한 의뢰에 최대 30컷까지 담을 수 있습니다.");
      if (
        new Set(products.map((p) => p.name.trim().toLowerCase())).size !==
        products.length
      )
        return setError("같은 제품명은 색상이나 품번으로 구분하세요.");
      if (
        products.some(
          (p) =>
            new Set(p.views.map((v) => v.label.trim())).size !== p.views.length,
        )
      )
        return setError("같은 컷은 수량을 늘려 주세요.");
    }
    if (step === 1) {
      if (draft.sample > draft.shoot || draft.shoot > draft.due)
        return setError("샘플 제출일, 본 촬영일, 최종 납기 순으로 선택하세요.");
      if (!draft.criteria.trim() || !draft.budget.trim())
        return setError("희망 견적과 검수 기준을 입력하세요.");
    }
    if (step < 2) return next(step + 1);
    send({ ...draft, products, requestId });
  }
  const today = new Date().toLocaleDateString("sv-SE");
  return (
    <div className="wizard">
      <h2>새 촬영 의뢰</h2>
      <div className="steps">
        {steps.map((label, i) => (
          <button
            key={label}
            disabled={i > step}
            aria-current={i === step ? "step" : undefined}
            onClick={() => next(i)}
          >
            <b>{i < step ? <Check size={15} /> : i + 1}</b>
            {label}
          </button>
        ))}
      </div>
      <form onSubmit={submit}>
        {step === 0 && (
          <>
            <label>
              의뢰할 스튜디오
              <select
                name="studio"
                value={draft.studio}
                onChange={(e) => set({ ...draft, studio: e.target.value })}
                required
              >
                <option value="">스튜디오 선택</option>
                {studios.map((s) => (
                  <option value={s.id} key={s.id}>
                    {s.name} · {categoriesOf(s).join(", ")} · {startingPrice(s)}
                  </option>
                ))}
              </select>
            </label>
            <ServicePrices studio={chosen} />
            <label>
              프로젝트명
              <input
                name="title"
                required
                maxLength={80}
                placeholder="예) 봄 컬렉션 상세 페이지 촬영"
                value={draft.title}
                onChange={(e) => set({ ...draft, title: e.target.value })}
              />
            </label>
            {products.map((p, i) => (
              <div className="sku" key={i}>
                <div className="between">
                  <b>제품 {i + 1}</b>
                  {products.length > 1 && (
                    <button
                      type="button"
                      aria-label={"제품 " + (i + 1) + " 삭제"}
                      onClick={() => update(products.filter((_, n) => n !== i))}
                    >
                      <Trash2 size={17} />
                    </button>
                  )}
                </div>
                <input
                  aria-label={"제품 " + (i + 1) + " 이름"}
                  name={"product" + i}
                  value={p.name}
                  placeholder="제품명 · 색상 또는 품번"
                  maxLength={60}
                  required
                  onChange={(e) => change(i, { name: e.target.value })}
                />
                {p.views.map((v, k) => {
                  const edit = (patch: Partial<View>) =>
                    change(i, {
                      views: p.views.map((x, t) =>
                        k === t ? { ...x, ...patch } : x,
                      ),
                    });
                  return (
                    <div className="viewRow" key={k}>
                      <input
                        aria-label={"촬영 유형 " + (k + 1)}
                        maxLength={32}
                        list="types"
                        placeholder="예) 디테일"
                        required
                        value={v.label}
                        onChange={(e) => edit({ label: e.target.value })}
                      />
                      <input
                        aria-label={v.label + " 수량"}
                        type="number"
                        min={1}
                        max={30}
                        required
                        value={v.count || ""}
                        onChange={(e) =>
                          edit({ count: Number(e.target.value) })
                        }
                      />
                      컷
                      <button
                        type="button"
                        disabled={p.views.length === 1}
                        aria-label={v.label + " 삭제"}
                        onClick={() =>
                          change(i, {
                            views: p.views.filter((_, n) => k !== n),
                          })
                        }
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  );
                })}
                <button
                  type="button"
                  className="subaction"
                  onClick={() =>
                    change(i, { views: [...p.views, { label: "", count: 1 }] })
                  }
                >
                  <Plus size={16} />
                  촬영 유형 추가
                </button>
              </div>
            ))}
            <datalist id="types">
              {["정면", "후면", "측면", "디테일", "연출", "착용"].map((t) => (
                <option value={t} key={t} />
              ))}
            </datalist>
            <button
              className="soft"
              type="button"
              onClick={() => update([...products, product()])}
            >
              제품 추가
            </button>
          </>
        )}
        {step === 1 && (
          <>
            <b className="row">
              <CalendarDays size={19} /> 희망 일정
            </b>
            <div className="fields">
              {Object.entries(dates).map(([k, l]) => (
                <label key={k}>
                  {l}
                  <input
                    type="date"
                    name={k}
                    required
                    min={today}
                    value={draft[k]}
                    onChange={(e) => set({ ...draft, [k]: e.target.value })}
                  />
                </label>
              ))}
            </div>
            <label>
              희망 견적
              <input
                name="budget"
                placeholder="예) 50만 원 이내 또는 협의"
                required
                maxLength={50}
                value={draft.budget}
                onChange={(e) => set({ ...draft, budget: e.target.value })}
              />
            </label>
            {!!templates.length && (
              <label>
                이전 기준 가져오기
                <select
                  defaultValue=""
                  onChange={(e) =>
                    set({
                      ...draft,
                      criteria:
                        templates.find((j) => String(j.id) === e.target.value)
                          ?.criteria || "",
                    })
                  }
                >
                  <option value="">직접 작성</option>
                  {templates.map((j) => (
                    <option value={j.id} key={j.id}>
                      {j.title}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label>
              검수 기준 및 전달 방식
              <textarea
                required
                maxLength={1500}
                name="criteria"
                placeholder="배경, 촬영 각도, 해상도, 전달 방식 등을 적어 주세요."
                value={draft.criteria}
                onChange={(e) => set({ ...draft, criteria: e.target.value })}
              />
            </label>
            <label>
              <input
                type="checkbox"
                checked={draft.returnItem}
                onChange={(e) =>
                  set({ ...draft, returnItem: e.target.checked })
                }
              />{" "}
              촬영 후 제품 반환 요청
            </label>
          </>
        )}
        {step === 2 && chosen && (
          <>
            <div className="studioMini">
              <img src={chosen.cover} alt="" />
              <div>
                <b>{chosen.name}</b>
                <p>
                  {[...categoriesOf(chosen), chosen.city]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
            </div>
            <h3>{draft.title}</h3>
            {products.map((p) => (
              <div key={p.name} className="between">
                <b>{p.name}</b>
                <span>
                  {p.views
                    .map((v) => v.label + " " + v.count + "컷")
                    .join(" · ")}
                </span>
              </div>
            ))}
            <div className="sku">
              {Object.entries(dates).map(([k, v]) => (
                <div key={k} className="between">
                  {v}
                  <b>{draft[k]}</b>
                </div>
              ))}
              <div className="between">
                희망 견적<b>{draft.budget}</b>
              </div>
            </div>
            <div>
              <b>
                검수 기준 ·{" "}
                {draft.returnItem ? "제품 반환 요청" : "반환 불필요"}
              </b>
              <p className="studioBio">{draft.criteria}</p>
            </div>
          </>
        )}
        {error && (
          <div role="alert" className="warn">
            {error}
          </div>
        )}
        <div className="between wizardFoot">
          <b>
            제품 {products.length}개 · 총 {count}컷
          </b>
          <div className="row">
            {step > 0 && (
              <button type="button" onClick={() => next(step - 1)}>
                <ArrowLeft size={16} />
                이전
              </button>
            )}
            <button key={step} className="primary">
              {step === 2 ? (
                <>
                  <Send size={17} />
                  견적 요청 보내기
                </>
              ) : (
                <>
                  다음
                  <ArrowRight size={17} />
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
