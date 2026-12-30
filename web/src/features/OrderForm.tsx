import { useLayoutEffect, useRef, useState } from "react";
import { CalendarDays, Minus, Plus } from "lucide-react";
import { won } from "../components/fields";
import { kindsFor } from "../components/studio";
import { earliestShoot, scheduleOf, shortDate } from "../components/schedule";
import {
  anglesFor,
  BACKGROUNDS,
  PriceLines,
  priceOf,
  RATIOS,
  REQUEST_LIMIT,
  RETOUCHES,
  withProduct,
  type Quote,
} from "./Estimate";
import ShootCalendar from "./ShootCalendar";

/** 상품 페이지 오른쪽의 촬영 신청서. 보내기 전에 의뢰서에서 한 번 더 확인한다. */
export default function OrderForm({
  studio,
  quote,
  change,
  switchProduct,
  submit,
}) {
  const box = useRef<HTMLFormElement>(null);
  const [calendar, toggle] = useState(false);
  const [error, fail] = useState("");
  const edit = (patch: Partial<Quote>) => {
    fail("");
    change({ ...quote, ...patch });
  };
  const product = studio.services.find((r) => r.specialty === quote.service);
  const maxCuts = product.maxCuts || 5;
  const price = priceOf(studio, quote);
  const angles = anglesFor(quote.kind);
  const minimum = studio.minCuts || 1;
  const maxItems = Math.floor(REQUEST_LIMIT / Math.max(1, quote.per));
  const stages = quote.shoot
    ? scheduleOf(studio, quote.shoot, quote.returnItem)
    : [];
  const delivery = stages.find((s) => s.id === "deliver")?.date;

  // 신청서가 화면보다 길면 끝까지 보인 뒤에 따라다니게 한다.
  useLayoutEffect(() => {
    const form = box.current;
    if (!form) return;
    const place = () => {
      const top = Math.min(90, innerHeight - form.offsetHeight - 96);
      form.style.top = top + "px";
    };
    const watch = new ResizeObserver(place);
    watch.observe(form);
    window.addEventListener("resize", place);
    return () => {
      watch.disconnect();
      window.removeEventListener("resize", place);
    };
  }, []);

  function send(e: React.FormEvent) {
    e.preventDefault();
    if (!quote.shoot) {
      toggle(true);
      fail("촬영 희망일을 선택하세요.");
    } else if (!quote.angles.length) fail("원하는 컷을 한 가지 이상 고르세요.");
    else if (quote.per * quote.items < minimum)
      fail(`이 스튜디오는 ${minimum}컷부터 의뢰할 수 있습니다.`);
    else return submit?.();
    box.current
      ?.querySelector(quote.shoot ? ".cuts" : ".dateButton")
      ?.scrollIntoView({ block: "center" });
  }

  return (
    <form id="order-form" ref={box} className="orderForm" onSubmit={send}>
      <h2>촬영 신청서</h2>
      <p className="hint">
        스튜디오에 전달되는 내용입니다. 보내기 전에 한 번 더 확인할 수 있습니다.
      </p>
      <p className="unitPrice">
        <strong>{won(product.price)}</strong> / 1{product.unit}
      </p>

      <h3>
        촬영 희망일 <em>필수</em>
      </h3>
      <button
        type="button"
        className="dateButton"
        aria-expanded={calendar}
        onClick={() => toggle(!calendar)}
      >
        <CalendarDays size={18} />
        {quote.shoot ? shortDate(quote.shoot) : "촬영 희망일을 선택하세요"}
      </button>
      {calendar && (
        <ShootCalendar
          value={quote.shoot}
          earliest={earliestShoot(studio)}
          stages={stages}
          choose={(shoot) => edit({ shoot, due: "" })}
        />
      )}
      {stages.length > 0 && (
        <div className="schedule" aria-live="polite">
          <b>{studio.name} 예상 일정</b>
          <ol>
            {stages.map((stage) => (
              <li key={stage.id} className={stage.id}>
                <span>{stage.label}</span>
                <time dateTime={stage.date}>{shortDate(stage.date)}</time>
              </li>
            ))}
          </ol>
          <p className="hint">
            주말과 공휴일을 뺀 예상일이며, 확정 일정은 견적서에서 안내됩니다.
            제품이 늦게 도착하면 촬영일도 미뤄질 수 있습니다.
          </p>
        </div>
      )}

      <label>
        컷 상품
        <select
          value={quote.service}
          onChange={(e) => switchProduct(e.target.value)}
        >
          {studio.services.map((r) => (
            <option key={r.specialty}>{r.specialty}</option>
          ))}
        </select>
      </label>
      <label>
        촬영 분류
        <select
          value={quote.kind}
          onChange={(e) =>
            edit(
              withProduct(
                studio,
                { ...quote, kind: e.target.value },
                quote.service,
              ),
            )
          }
        >
          {kindsFor(studio, quote.service).map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>

      <fieldset className="cuts">
        <legend>
          원하는 컷 <em>필수</em>
          <span>
            {quote.angles.length} / {maxCuts}컷
          </span>
        </legend>
        {angles.map((angle) => {
          const checked = quote.angles.includes(angle);
          return (
            <label key={angle}>
              <input
                type="checkbox"
                checked={checked}
                disabled={!checked && quote.angles.length >= maxCuts}
                onChange={() => {
                  const next = angles.filter((a) =>
                    a === angle ? !checked : quote.angles.includes(a),
                  );
                  const per = next.length;
                  edit({
                    angles: next,
                    per,
                    items: Math.min(
                      quote.items,
                      Math.floor(REQUEST_LIMIT / Math.max(1, per)),
                    ),
                  });
                }}
              />
              {angle}
            </label>
          );
        })}
      </fieldset>

      <div className="itemCount">
        <span>촬영할 제품 수(SKU)</span>
        <div>
          <button
            type="button"
            aria-label="제품 수 줄이기"
            disabled={quote.items <= 1}
            onClick={() => edit({ items: quote.items - 1 })}
          >
            <Minus size={16} />
          </button>
          <output>{quote.items}개</output>
          <button
            type="button"
            aria-label="제품 수 늘리기"
            disabled={quote.items >= maxItems}
            onClick={() => edit({ items: quote.items + 1 })}
          >
            <Plus size={16} />
          </button>
        </div>
        {quote.items >= maxItems && (
          <p className="hint">
            의뢰 한 건에는 {REQUEST_LIMIT}컷까지 담을 수 있습니다.
          </p>
        )}
      </div>
      <label>
        제품명과 색상 <small>선택</small>
        <textarea
          rows={2}
          maxLength={900}
          placeholder={"한 줄에 하나씩 적어 주세요.\n예) 린넨 셔츠 · 화이트"}
          value={quote.names}
          onChange={(e) => edit({ names: e.target.value })}
        />
      </label>

      <div className="pair">
        <label>
          배경
          <select
            value={quote.background}
            onChange={(e) =>
              edit({
                background: e.target.value,
                format: e.target.value === "투명" ? "PNG" : quote.format,
              })
            }
          >
            {BACKGROUNDS.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          이미지 비율
          <select
            value={quote.ratio}
            onChange={(e) => edit({ ratio: e.target.value })}
          >
            {RATIOS.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          납품 파일형식
          <select
            value={quote.format}
            onChange={(e) => edit({ format: e.target.value })}
          >
            <option disabled={quote.background === "투명"}>JPG</option>
            <option>PNG</option>
          </select>
        </label>
        <label>
          보정 범위
          <select
            value={quote.retouch}
            onChange={(e) =>
              edit({
                retouch: e.target.value,
                addons: { ...quote.addons, retouch: 0 },
              })
            }
          >
            {RETOUCHES.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
      </div>
      <label>
        이미지 요청 납품일자
        <input
          type="date"
          min={quote.shoot || earliestShoot(studio)}
          value={quote.due || delivery || ""}
          disabled={!quote.shoot}
          onChange={(e) => edit({ due: e.target.value })}
        />
      </label>
      {quote.due && delivery && quote.due < delivery && (
        <p className="warn">
          예상 납품일({shortDate(delivery)})보다 빠릅니다. 스튜디오와 협의가
          필요합니다.
        </p>
      )}
      <label>
        참고 이미지 링크 <small>선택</small>
        <input
          type="url"
          maxLength={300}
          placeholder="https://"
          value={quote.link}
          onChange={(e) => edit({ link: e.target.value })}
        />
      </label>
      <label>
        촬영 요청사항 <small>선택</small>
        <textarea
          rows={3}
          maxLength={700}
          placeholder="강조할 부분, 피해야 할 구도, 사용할 쇼핑몰 등을 적어 주세요."
          value={quote.note}
          onChange={(e) => edit({ note: e.target.value })}
        />
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={quote.returnItem}
          onChange={(e) => edit({ returnItem: e.target.checked })}
        />
        촬영 후 제품을 돌려받을게요
      </label>

      {price && <PriceLines price={price} />}
      {error && (
        <p className="warn" role="alert">
          {error}
        </p>
      )}
      {submit && <button className="primary">촬영 의뢰하기</button>}
    </form>
  );
}
