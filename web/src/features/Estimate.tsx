import { Minus, Plus } from "lucide-react";
import { won } from "../components/fields";
import { discountFor, kindsFor } from "../components/studio";

export const REQUEST_LIMIT = 30; // 의뢰 한 건에 넣을 수 있는 컷 수
const MAX_PER = 5; // SKU당 최대 컷 수를 정하지 않은 상품
const MAX_ITEMS = 100;

export type Quote = {
  service: string;
  kind: string;
  per: number;
  items: number;
  angles: string[];
  names: string;
  background: string;
  ratio: string;
  format: string;
  retouch: string;
  shoot: string;
  due: string;
  link: string;
  note: string;
  returnItem: boolean;
  addons: { complex: number; detail: number; retouch: number; source: number };
  test: number; // 본 촬영 전에 찍는 테스트 컷 수
  rush: boolean;
  tax: boolean;
};

/** 스튜디오 견적에 자주 붙는 추가 항목. 단가는 공개 가격을 참고한 예시다. */
export const ADDONS: {
  id: keyof Quote["addons"];
  label: string;
  unit: string;
  note: string;
  accessory?: string;
  price: number;
}[] = [
  {
    id: "complex",
    label: "손이 많이 가는 제품",
    unit: "개",
    note: "아우터, 후드, 원피스처럼 두껍거나 디테일이 많은 옷",
    accessory: "금속, 에나멜처럼 반사가 심하거나 형태가 복잡한 제품",
    price: 4000,
  },
  {
    id: "detail",
    label: "디테일컷 추가",
    unit: "컷",
    note: "라벨, 단추, 봉제선, 원단을 가까이 찍는 컷",
    price: 3000,
  },
  {
    id: "retouch",
    label: "정밀 보정",
    unit: "컷",
    note: "기본 색 보정을 넘어 주름과 형태까지 다듬는 작업",
    price: 16500,
  },
  {
    id: "source",
    label: "편집용 파일(PSD)",
    unit: "컷",
    note: "디자이너가 다시 편집할 수 있는 원본 작업 파일",
    price: 4000,
  },
];

export const BACKGROUNDS = ["화이트", "라이트 그레이", "투명", "요청사항 참고"];
export const RATIOS = ["1:1", "4:5", "3:4", "원본 비율"];
export const RETOUCHES = ["기본 보정", "추가 보정(견적 협의)"];
/** 촬영 분류마다 고를 수 있는 촬영 각도 */
export const anglesFor = (kind: string) =>
  kind.startsWith("잡화")
    ? ["정면", "측면", "후면", "바닥·내부", "디테일", "소재 확대"]
    : ["정면", "후면", "측면", "넥라인·허리", "디테일", "원단 확대"];

/** 상품을 바꾸면 그 상품에서 고를 수 없는 분류와 각도를 정리한다. */
export function withProduct(studio, quote: Quote, service: string): Quote {
  const kinds = kindsFor(studio, service);
  const kind = kinds.includes(quote.kind) ? quote.kind : kinds[0];
  const limit = perCut(studio).find((r) => r.specialty === service)?.maxCuts;
  const per = Math.min(Math.max(1, quote.per), limit || MAX_PER);
  const kept = quote.angles.filter((a) => anglesFor(kind).includes(a));
  const rest = anglesFor(kind).filter((a) => !kept.includes(a));
  return {
    ...quote,
    service,
    per,
    kind,
    angles: [...kept, ...rest].slice(0, per),
  };
}

const perCut = (studio) =>
  (studio.services || []).filter((r) => r.unit === "컷");

export function firstQuote(studio): Quote {
  const service = perCut(studio)[0]?.specialty || "";
  const kind = kindsFor(studio, service)[0] || "";
  return {
    service,
    kind,
    per: 2,
    items: Math.max(5, Math.ceil((studio.minCuts || 1) / 2)),
    angles: anglesFor(kind).slice(0, 2),
    names: "",
    background: BACKGROUNDS[0],
    ratio: RATIOS[0],
    format: "JPG",
    retouch: RETOUCHES[0],
    shoot: "",
    due: "",
    link: "",
    note: "",
    returnItem: true,
    addons: { complex: 0, detail: 0, retouch: 0, source: 0 },
    test: 1,
    rush: false,
    tax: false,
  };
}

/** 모의 견적을 계산한다. 컷 단위 요금이 없는 스튜디오는 null이다. */
export function priceOf(studio, quote: Quote) {
  const service = perCut(studio).find((r) => r.specialty === quote.service);
  if (!service) return null;
  const cuts = quote.per * quote.items;
  const percent = discountFor(studio.discounts, cuts);
  const full = service.price * cuts;
  const discount = Math.round((full * percent) / 100);
  // 손이 많이 가는 제품은 그 제품의 모든 컷에, 나머지는 고른 컷 수에 붙는다.
  const every = cuts + quote.addons.detail;
  const addons = ADDONS.map(({ id, label, price }) => {
    const count =
      id === "complex"
        ? Math.min(quote.addons.complex, quote.items) * quote.per
        : id === "detail"
          ? quote.addons.detail
          : Math.min(quote.addons[id], every);
    return { id, label, count, amount: count * price };
  }).filter((row) => row.count > 0);
  // 테스트 촬영은 상품의 컷당 가격으로 계산하고 수량 할인에 넣지 않는다.
  const test = service.price * quote.test;
  const supply =
    full - discount + test + addons.reduce((sum, row) => sum + row.amount, 0);
  const tax = quote.tax ? Math.round(supply / 10) : 0;
  const total = supply + tax;
  return {
    cuts,
    percent,
    full,
    discount,
    test,
    testCuts: quote.test,
    addons,
    tax,
    rush: quote.rush,
    total,
    service,
  };
}

/** 단가, 할인, 추가 항목, 합계를 순서대로 보여 준다. */
export function PriceLines({ price }) {
  return (
    <dl aria-live="polite">
      <div>
        <dt>
          {won(price.service.price)} × {price.cuts}컷
        </dt>
        <dd>{won(price.full)}</dd>
      </div>
      {price.percent > 0 && (
        <div>
          <dt>수량 할인 {price.percent}%</dt>
          <dd>-{won(price.discount)}</dd>
        </div>
      )}
      <div>
        <dt>테스트 촬영 {price.testCuts}컷</dt>
        <dd>{won(price.test)}</dd>
      </div>
      {price.addons.map((row) => (
        <div key={row.id}>
          <dt>
            {row.label} {row.count}컷
          </dt>
          <dd>{won(row.amount)}</dd>
        </div>
      ))}
      {price.rush && (
        <div>
          <dt>급행 작업</dt>
          <dd>견적 협의</dd>
        </div>
      )}
      {price.tax > 0 && (
        <div>
          <dt>부가세 10%</dt>
          <dd>{won(price.tax)}</dd>
        </div>
      )}
      <div className="total">
        <dt>예상 금액</dt>
        <dd>{won(price.total)}</dd>
      </div>
    </dl>
  );
}

export function Stepper({ label, unit, value, max, change, min = 1 }) {
  const set = (n: number) => change(Math.min(max, Math.max(min, n || min)));
  return (
    <div className="stepper">
      <span>{label}</span>
      <div>
        <button
          type="button"
          aria-label={label + " 줄이기"}
          disabled={value <= min}
          onClick={() => set(value - 1)}
        >
          <Minus size={16} />
        </button>
        <input
          type="number"
          inputMode="numeric"
          aria-label={label}
          min={min}
          max={max}
          value={value}
          onChange={(e) => set(Math.floor(Number(e.target.value)))}
        />
        <span>{unit}</span>
        <button
          type="button"
          aria-label={label + " 늘리기"}
          disabled={value >= max}
          onClick={() => set(value + 1)}
        >
          <Plus size={16} />
        </button>
      </div>
    </div>
  );
}

export default function Estimate({ studio, quote, change }) {
  const price = priceOf(studio, quote);
  const minimum = studio.minCuts || 1;
  if (!price)
    return (
      <div className="estimate">
        <h2>모의 견적</h2>
        <p>컷 단위 요금이 없어 견적을 미리 계산할 수 없습니다.</p>
      </div>
    );
  const edit = (patch: Partial<Quote>) => change({ ...quote, ...patch });
  const kinds = kindsFor(studio, quote.service);
  const maxCuts = price.service.maxCuts || MAX_PER;
  return (
    <div className="estimate">
      <h2>모의 견적</h2>
      <label>
        컷 종류
        <select
          value={quote.service}
          onChange={(e) => change(withProduct(studio, quote, e.target.value))}
        >
          {perCut(studio).map((r) => (
            <option key={r.specialty}>{r.specialty}</option>
          ))}
        </select>
      </label>
      <label>
        촬영 분류
        <select
          value={quote.kind}
          onChange={(e) =>
            change(
              withProduct(
                studio,
                { ...quote, kind: e.target.value },
                quote.service,
              ),
            )
          }
        >
          {kinds.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      <Stepper
        label="SKU 수량"
        unit="개"
        value={quote.items}
        max={MAX_ITEMS}
        change={(items) => edit({ items })}
      />
      <Stepper
        label="SKU당 컷 수"
        unit="컷"
        value={quote.per}
        max={maxCuts}
        change={(per) =>
          change(withProduct(studio, { ...quote, per }, quote.service))
        }
      />
      <PriceLines price={price} />
      {price.cuts < minimum && (
        <p className="warn" role="alert">
          이 스튜디오는 {minimum}컷부터 의뢰할 수 있습니다.
        </p>
      )}
      {price.cuts > REQUEST_LIMIT && (
        <p className="hint">
          의뢰 한 건에는 {REQUEST_LIMIT}컷까지 담을 수 있습니다. 나머지는 의뢰를
          나눠 보내 주세요.
        </p>
      )}
      <p className="hint">
        최종 금액은 스튜디오가 보내는 견적서에서 확정됩니다.
      </p>
    </div>
  );
}
