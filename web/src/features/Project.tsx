import Inspection from "./Inspection";
import WorkOrderDownload from "./WorkOrderDownload";
import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { dates, costs, won, Field } from "../components/fields";
import DeliveryForm from "./DeliveryForm";
import { ArchivePanel } from "./StudioTools";

export default function Project({
  job: j,
  chatButton,
  brand,
  act,
  form,
  run,
  upload,
  view,
  go,
  u,
  request,
  refresh,
  deliveryEnabled,
}) {
  const st = j.status,
    q = j.quotes.at(-1),
    sample = j.samples.at(-1),
    last = j.events.at(-1),
    studio = !brand;
  const reviewEnabled = brand && Boolean(u.active);
  const [method, setMethod] = useState("cuts");
  const zip = Boolean(j.deliveries?.length);
  const canChoose =
    deliveryEnabled &&
    studio &&
    st === "본 촬영" &&
    !j.files.some((v) => v.length);
  const [total, price] = useState<number | null>(null);
  const sum = (values) =>
    Object.keys(costs).reduce((n, k) => n + Number(values[k] || 0), 0);
  const inState = (...s) => s.includes(st);
  const button = (action, label, style = "primary", disabled = false) => (
    <button
      type="button"
      className={style}
      disabled={disabled}
      onClick={() => run(() => act(action, j))}
    >
      {label}
    </button>
  );
  const note = (action, label, index = -1, disabled = false) => (
    <form onSubmit={form((b) => act(action, j, { ...b, index }))}>
      <Field
        name="note"
        label={label + " 사유"}
        placeholder="구체적인 내용을 입력하세요."
        disabled={disabled}
      />
      <button className="soft" disabled={disabled}>
        {label}
      </button>
    </form>
  );
  const picture = (p, label) => (
    <button className="image" onClick={() => view(p)}>
      <img src={p} alt={label} />
      {label} · 확대
    </button>
  );
  const file = (name, label) => (
    <Field
      key={name}
      name={name}
      label={label}
      type="file"
      accept="image/jpeg,image/png"
    />
  );
  const stages = [
    "견적 협의",
    "제품 전달",
    "샘플 테스트",
    "본 촬영",
    "검수",
    "완료",
  ];
  const step =
    st == "완료"
      ? 5
      : inState("납품 검수", "수정 요청")
        ? 4
        : st == "본 촬영"
          ? 3
          : st.includes("샘플")
            ? 2
            : st.includes("제품")
              ? 1
              : 0;
  return (
    <section className="work">
      <div className="between">
        <button className="row" onClick={() => go(u.role)}>
          <ArrowLeft size={17} /> 프로젝트 목록
        </button>
        {chatButton}
      </div>
      <h2>
        {j.title} <em>{st}</em>
      </h2>
      <div className="progress">
        {stages.map((s, i) => (
          <span className={i <= step ? "done" : ""} key={i}>
            {s}
          </span>
        ))}
      </div>
      <div className="columns">
        <div>
          <div className="panel">
            <h3>{st}</h3>
            {studio && !zip && inState("본 촬영", "수정 요청") && (
              <WorkOrderDownload
                jobId={j.id}
                active={Boolean(u.active)}
                hasCuts={Boolean(j.cutDetails?.length)}
                run={run}
              />
            )}
            {!zip && last.note && (
              <p className="warn">
                {last.by} · {last.note}
              </p>
            )}
            {studio && inState("견적 요청", "재견적 요청") ? (
              <>
                <form
                  onChange={(e) =>
                    price(
                      sum(Object.fromEntries(new FormData(e.currentTarget))),
                    )
                  }
                  onSubmit={form((b) => act("quote", j, b))}
                >
                  <div className="fields">
                    {Object.entries(dates).map(([k, v]) => (
                      <Field
                        key={k}
                        type="date"
                        label={v}
                        name={k}
                        value={q?.[k] || j[k]}
                      />
                    ))}
                  </div>
                  <div className="fields two">
                    {Object.entries(costs).map(([k, v]) => (
                      <Field
                        key={k}
                        type="number"
                        label={v + " (원)"}
                        name={k}
                        value={q?.[k] ?? 0}
                      />
                    ))}
                  </div>
                  <Field
                    type="area"
                    name="terms"
                    value={q?.terms}
                    label="세금 포함 여부 · 수정 범위 · 반환 조건"
                  />
                  <div className="quoteValue">
                    견적 합계<strong>{won(total ?? sum(q || {}))}</strong>
                  </div>
                  <button className="primary">견적서 보내기</button>
                </form>
                <details>
                  <summary>진행 불가</summary>
                  {note("decline", "거절")}
                </details>
              </>
            ) : brand && inState("견적 요청", "재견적 요청") ? (
              <>
                <p>스튜디오의 견적 회신을 기다리고 있습니다.</p>
                {button("cancel", "의뢰 철회", "soft")}
              </>
            ) : brand && st == "견적 검토" ? (
              <>
                <div className="quoteValue">
                  최신 견적 v{j.quotes.length}
                  <strong>{won(sum(q))}</strong>
                </div>
                <p>
                  희망 견적 {j.budget} · 유효기한 {q.valid}
                </p>
                {["sample", "shoot", "due"].map((k) => (
                  <p key={k} className="between">
                    {dates[k]}
                    <b>{j[k] === q[k] ? q[k] : j[k] + " → " + q[k]}</b>
                  </p>
                ))}
                <p>{q.terms}</p>
                <div className="actions">
                  {button("approve", "일정·견적 확정")}
                  {button("cancel", "거절 후 철회", "soft")}
                </div>
                {note("change", "견적 변경 요청")}
              </>
            ) : brand && inState("거절", "철회") ? (
              <button className="primary" onClick={() => request()}>
                다른 스튜디오에 의뢰
              </button>
            ) : brand && st == "제품 전달 대기" ? (
              button("send", "제품 전달 완료")
            ) : studio && st == "제품 수령 대기" ? (
              button("receive", "제품 상태 확인 · 수령 완료")
            ) : studio && inState("샘플 촬영", "샘플 수정") ? (
              <form
                onSubmit={form(async (b) =>
                  act("sample", j, { photo: await upload(b.file, j.id) }),
                )}
              >
                {file("file", "테스트 샘플 · JPG/PNG 12MB 이하")}
                <button className="primary">샘플 제출</button>
              </form>
            ) : brand && st == "샘플 검토" ? (
              <>
                {picture(sample.photo, "테스트 샘플")}
                <p>{j.criteria}</p>
                {!reviewEnabled && (
                  <p className="warn">
                    구독 복구 후 샘플을 검수할 수 있습니다.
                  </p>
                )}
                {button("accept", "샘플 승인", "primary", !reviewEnabled)}
                {note("retry", "샘플 수정 요청", -1, !reviewEnabled)}
              </>
            ) : studio && st == "샘플 승인" ? (
              button("start", "본 촬영 시작")
            ) : zip || (studio && inState("본 촬영", "수정 요청")) ? (
              <>
                {canChoose && (
                  <div
                    className="shipSwitch"
                    role="group"
                    aria-label="납품 방식"
                  >
                    <button
                      aria-pressed={method === "cuts"}
                      onClick={() => setMethod("cuts")}
                    >
                      컷별 납품
                    </button>
                    <button
                      aria-pressed={method === "zip"}
                      onClick={() => setMethod("zip")}
                    >
                      ZIP 일괄 납품
                    </button>
                  </div>
                )}
                {zip || (canChoose && method === "zip") ? (
                  <ArchivePanel
                    {...{ j, brand, act, refresh, go, run, form }}
                    active={!!u.active}
                  />
                ) : (
                  <DeliveryForm
                    key={j.id}
                    job={j}
                    form={form}
                    upload={upload}
                    refresh={refresh}
                    deliver={(photos, version) =>
                      act("deliver", j, { photos, version })
                    }
                  />
                )}
                {st === "완료" &&
                  studio &&
                  j.returnState === "반환 대기" &&
                  button("return", "제품 반환 발송 완료")}
                {st === "완료" &&
                  brand &&
                  j.returnState === "반환 발송" &&
                  button("confirmReturn", "반환 제품 수령 확인")}
              </>
            ) : st == "완료" ? (
              <>
                <p>모든 컷이 승인되었습니다.</p>
                {brand && (
                  <div className="actions">
                    <a
                      className="primary"
                      href={`/api/jobs/${j.id}/approved-photos.zip`}
                    >
                      승인본 ZIP 다운로드
                    </a>
                  </div>
                )}
                {studio &&
                  j.returnState == "반환 대기" &&
                  button("return", "제품 반환 발송 완료")}
                {brand &&
                  j.returnState == "반환 발송" &&
                  button("confirmReturn", "반환 제품 수령 확인")}
              </>
            ) : st == "납품 검수" && brand ? (
              <p>
                아래에서 필수 컷을 하나씩 검수하세요. 모든 컷을 판정하면 결과가
                전달됩니다.
              </p>
            ) : (
              <p>
                {inState("거절", "철회")
                  ? "종료된 의뢰입니다."
                  : (brand ? "스튜디오" : "브랜드") +
                    "의 처리를 기다리고 있습니다."}
              </p>
            )}
          </div>
          {j.files[0].length > 0 && (
            <Inspection
              key={j.id + "-" + j.events.length}
              job={j}
              brand={brand}
              reviewEnabled={reviewEnabled}
              view={view}
              decide={(index, approve, note) =>
                run(() => act(approve ? "pass" : "reject", j, { index, note }))
              }
            />
          )}
          {j.samples.length > 0 && (
            <div className="panel">
              <h3>샘플 이력</h3>
              {j.samples.map((a, i) => (
                <div key={i}>
                  {picture(
                    a.photo,
                    "v" + (i + 1) + " · " + (a.result || "검토 중"),
                  )}
                  <p>{a.note}</p>
                </div>
              ))}
            </div>
          )}
        </div>
        <aside>
          {sample?.result == "샘플 승인" && (
            <div className="panel">{picture(sample.photo, "승인 샘플")}</div>
          )}
          {j.quotes
            .slice()
            .reverse()
            .map((v, i) => (
              <details key={i} className="panel" open={!i}>
                <summary>
                  견적 v{j.quotes.length - i} ·{" "}
                  {won(Object.keys(costs).reduce((n, k) => n + v[k], 0))}
                </summary>
                {Object.entries({ ...dates, ...costs }).map(([k, l]) => (
                  <p key={k} className="between">
                    {l}
                    <b>{k in costs ? won(v[k]) : v[k]}</b>
                  </p>
                ))}
                <p>{v.terms}</p>
              </details>
            ))}
          <div className="panel">
            <h3>의뢰 내용</h3>
            <p>
              {j.brand} → {j.studio}
            </p>
            <p>{j.cuts.join(" · ")}</p>
            <p>{j.criteria}</p>
            <p>{j.returnState}</p>
            <p>희망 견적　{j.budget}</p>
            {["sample", "shoot", "due"].map((k) => (
              <p className="between" key={k}>
                {dates[k]} <b>{j[k]}</b>
              </p>
            ))}
          </div>
          <div className="panel">
            <h3>진행 기록</h3>
            {j.events
              .slice()
              .reverse()
              .map((e, i) => (
                <p key={i}>
                  <small>
                    {e.time} · {e.by}
                  </small>
                  <br />
                  {e.status} {e.note}
                </p>
              ))}
          </div>
        </aside>
      </div>
    </section>
  );
}
