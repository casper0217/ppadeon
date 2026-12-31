import { useState } from "react";
import {
  costs,
  requestDates,
  Field,
  MoneyField,
  won,
} from "../components/fields";

export const quoteTotal = (values) =>
  Object.keys(costs).reduce((n, k) => n + Number(values[k] || 0), 0);

export function QuoteForm({ job, form, act }) {
  const previous = job.quotes.at(-1);
  const bid = job.selectedBid;
  const [amounts, setAmounts] = useState(() =>
    Object.fromEntries(
      Object.keys(costs).map((k) => [
        k,
        String(previous?.[k] ?? (k === "mainCost" ? bid?.budget : 0) ?? 0),
      ]),
    ),
  );
  return (
    <form onSubmit={form((body) => act("quote", job, body))}>
      {bid && (
        <aside className="flowNotice">
          <b>선정된 제안 {won(bid.budget)}</b> · 테스트 {bid.sample} · 납기{" "}
          {bid.due}
          {!previous && (
            <p>
              지원한 총액을 본 촬영비에 넣었어요. 필요한 항목으로 나눠서
              보내세요.
            </p>
          )}
          {quoteTotal(amounts) !== bid.budget && (
            <strong>
              지원 금액과 차이 {quoteTotal(amounts) > bid.budget ? "+" : "−"}
              {won(Math.abs(quoteTotal(amounts) - bid.budget))}
            </strong>
          )}
        </aside>
      )}
      <div className="fields two">
        {Object.entries(requestDates).map(([key, label]) => (
          <Field
            key={key}
            type="date"
            label={label}
            name={key}
            value={previous?.[key] || bid?.[key] || job[key]}
          />
        ))}
      </div>
      <p>테스트 촬영 승인 후 본 촬영일과 최종 납기를 다시 협의합니다.</p>
      <div className="fields two">
        {Object.entries(costs).map(([key, label]) => (
          <MoneyField
            key={key}
            name={key}
            label={label}
            value={amounts[key]}
            change={(value) => setAmounts((old) => ({ ...old, [key]: value }))}
          />
        ))}
      </div>
      {Number(amounts.otherCost) > 0 && (
        <Field
          name="otherReason"
          label="기타 추가비용 사유"
          value={previous?.otherReason}
          maxLength={300}
          pattern=".*\S.*"
          placeholder="예) 합성, 추가 수정, 고화질 오프라인 인쇄"
        />
      )}
      <Field
        type="area"
        name="terms"
        value={previous?.terms ?? bid?.scope}
        maxLength={800}
        label="세금 포함 여부 · 수정 범위 · 반환 조건"
      />
      <p>
        작업본 수정은 첫 회 무료입니다. 두 번째부터는 비용을 합의한 후
        진행합니다.
      </p>
      <div className="quoteValue" aria-live="polite">
        견적 합계<strong>{won(quoteTotal(amounts))}</strong>
      </div>
      <button className="primary">견적서 보내기</button>
    </form>
  );
}

export function ScheduleForm({ job, form, act }) {
  const quote = job.quotes.at(-1);
  const earliest = [
    new Date().toLocaleDateString("sv-SE"),
    quote.sample,
  ].sort()[1];
  const [shoot, setShoot] = useState("");
  return (
    <form onSubmit={form((body) => act("proposeSchedule", job, body))}>
      <h4>본 촬영 일정 조정</h4>
      <p>
        견적서의 납기 예정일은 {quote.due}입니다. 브랜드가 동의하면 일정이
        확정됩니다.
      </p>
      <div className="fields two">
        <Field
          name="shoot"
          label="본 촬영일"
          type="date"
          min={earliest}
          onChange={(e) => setShoot(e.target.value)}
        />
        <Field
          name="due"
          label="최종 납기일"
          type="date"
          min={shoot || earliest}
          value={quote.due}
        />
      </div>
      <button className="primary">일정 제안하기</button>
    </form>
  );
}

export function RevisionFee({ job, form, act }) {
  const [amount, setAmount] = useState("");
  return (
    <form onSubmit={form((body) => act("proposeFee", job, body))}>
      <h4>{job.revisionCount}회차 수정</h4>
      <MoneyField
        name="amount"
        label="추가 수정비"
        value={amount}
        change={setAmount}
      />
      <Field
        name="note"
        label="수정비 산정 사유"
        maxLength={300}
        placeholder="예) 배경 합성 추가 · 작업 누락 보완은 0원 제안 가능"
      />
      <button className="primary">수정비 제안하기</button>
    </form>
  );
}

export function Settlement({ job, brand, button }) {
  const { amount, state } = job.settlement;
  const [confirm, setConfirm] = useState(false);
  const paying = state === "정산 대기";
  const canRecord = brand ? paying : state === "입금 확인 대기";
  return (
    <div className="panel">
      <h3>정산 · {state}</h3>
      <p className="between">
        확정 견적 <b>{won(quoteTotal(job.quotes.at(-1)))}</b>
      </p>
      {job.approvedFees?.map((fee) => (
        <p className="between" key={fee.round}>
          {fee.round}회차 수정 · {fee.reason} <b>{won(fee.amount)}</b>
        </p>
      ))}
      <div className="quoteValue">
        정산 금액<strong>{won(amount)}</strong>
      </div>
      <p>
        외부에서 지급한 금액을 확인하는 기록입니다. 실제 송금은 이루어지지
        않습니다.
      </p>
      {canRecord && (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={confirm}
              onChange={(e) => setConfirm(e.target.checked)}
            />
            {paying
              ? "스튜디오에 지급을 마쳤습니다."
              : "정산 금액을 받았습니다."}
          </label>
          {button(
            paying ? "markPaid" : "confirmPaid",
            paying ? "지급 완료 기록" : "입금 확인",
            "primary",
            !confirm,
          )}
        </>
      )}
    </div>
  );
}
