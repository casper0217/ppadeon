import { won } from "../components/fields";
import {
  ADDONS,
  PriceLines,
  priceOf,
  REQUEST_LIMIT,
  RETOUCHES,
  Stepper,
  withProduct,
  type Quote,
} from "./Estimate";

/** 상품 페이지의 모의 견적. 여기서 바꾼 조건은 신청서에 그대로 이어진다. */
export default function QuoteBuilder({ studio, quote, change }) {
  const price = priceOf(studio, quote);
  if (!price) return null;
  const edit = (patch: Partial<Quote>) => change({ ...quote, ...patch });
  const limits = {
    complex: quote.items,
    detail: REQUEST_LIMIT,
    retouch: price.cuts + quote.addons.detail,
    source: price.cuts + quote.addons.detail,
  };
  const minimum = studio.minCuts || 1;
  const facts = [
    ["최소 주문", `${minimum}컷부터`],
    [
      "테스트 촬영",
      `본 촬영 전에 ${quote.test}컷을 먼저 찍어 확인합니다. 1컷에 ${won(price.service.price)}이며 수량 할인은 적용되지 않습니다.`,
    ],
    ["기본 포함", studio.includes?.join(", ")],
    [
      "무료 수정",
      studio.revisions
        ? `${studio.revisions}회, 이후 수정은 견적 협의`
        : "견적에서 협의",
    ],
    ["배송비", "보내고 돌려받는 비용은 보통 브랜드가 부담합니다."],
    ["재촬영", "촬영 뒤 구도나 컷 구성을 바꾸면 비용이 추가될 수 있습니다."],
  ].filter(([, value]) => value);
  return (
    <div className="estimate quoteBuilder">
      <h2>모의 견적</h2>
      <p className="hint">
        {studio.name} · {quote.service}
      </p>
      <section>
        <h3>기본 촬영비</h3>
        <Stepper
          label="제품 수(SKU)"
          unit="개"
          value={quote.items}
          max={Math.floor(REQUEST_LIMIT / Math.max(1, quote.per))}
          change={(items) => edit({ items })}
        />
        <Stepper
          label="제품당 컷 수"
          unit="컷"
          value={quote.per}
          max={Math.min(
            price.service.maxCuts || 5,
            Math.floor(REQUEST_LIMIT / quote.items),
          )}
          change={(per) =>
            change(withProduct(studio, { ...quote, per }, quote.service))
          }
        />
      </section>
      <section>
        <h3>테스트 촬영비</h3>
        <div className="addon">
          <p>
            <b>테스트 촬영</b>
            <small>본 촬영 전에 조명, 배경, 구도를 확인하는 컷</small>
            <small>{won(price.service.price)} / 1컷</small>
          </p>
          <Stepper
            label="테스트 촬영"
            unit="컷"
            value={quote.test}
            max={3}
            change={(test) => edit({ test })}
          />
        </div>
      </section>
      <section>
        <h3>추가 항목</h3>
        {ADDONS.map((addon) => (
          <div className="addon" key={addon.id}>
            <p>
              <b>{addon.label}</b>
              <small>
                {quote.kind.startsWith("잡화") && addon.accessory
                  ? addon.accessory
                  : addon.note}
              </small>
              <small>참고 단가 {won(addon.price)} / 1컷</small>
            </p>
            <Stepper
              label={addon.label}
              unit={addon.unit}
              min={0}
              value={Math.min(quote.addons[addon.id], limits[addon.id])}
              max={limits[addon.id]}
              change={(count) =>
                edit({
                  addons: { ...quote.addons, [addon.id]: count },
                  ...(addon.id === "retouch" && {
                    retouch: RETOUCHES[count ? 1 : 0],
                  }),
                })
              }
            />
          </div>
        ))}
        <label className="check">
          <input
            type="checkbox"
            checked={quote.rush}
            onChange={(e) => edit({ rush: e.target.checked })}
          />
          <span>
            급행 작업 <small>비용은 스튜디오와 협의</small>
          </span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={quote.tax}
            onChange={(e) => edit({ tax: e.target.checked })}
          />
          <span>
            세금계산서 발행 <small>부가세 10% 추가</small>
          </span>
        </label>
      </section>
      <section>
        <h3>견적 전에 확인할 조건</h3>
        <dl className="facts">
          {facts.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </section>
      <PriceLines price={price} />
      {price.cuts < minimum && (
        <p className="warn" role="alert">
          이 스튜디오는 {minimum}컷부터 의뢰할 수 있습니다.
        </p>
      )}
      <p className="hint">
        추가 항목의 단가는 여러 스튜디오의 공개 가격을 참고한 예시입니다. 최종
        금액은 스튜디오가 보내는 견적서에서 확정됩니다.
      </p>
    </div>
  );
}
