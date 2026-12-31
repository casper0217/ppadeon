import {
  QuoteForm,
  ScheduleForm,
  RevisionFee,
  Settlement,
  quoteTotal as sum,
} from "./QuoteWorkflow";
import { nextJob } from "./Workspace";
import Inspection from "./Inspection";
import WorkOrderDownload from "./WorkOrderDownload";
import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import {
  budgetLabel,
  requestDates,
  costs,
  won,
  Field,
  displayStage,
} from "../components/fields";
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
  repeatStudio,
  refresh,
  deliveryEnabled,
}) {
  const st = j.status,
    q = j.quotes.at(-1),
    sample = j.samples.at(-1),
    last = j.events.at(-1),
    studio = !brand;
  // Only the initial system message in older projects uses the previous label.
  const eventNote = (event: { note: string }) =>
    j.selectedBid && event === j.events[0] && event.note === "공개 의뢰에서 작업자를 선정했습니다."
      ? "공개프로젝트에서 작업자를 선정했습니다."
      : event.note;
  const reviewEnabled = brand && Boolean(u.active);
  const [method, setMethod] = useState("cuts");
  const zip = Boolean(j.deliveries?.length);
  const canChoose =
    deliveryEnabled &&
    studio &&
    st === "본 촬영" &&
    !j.files.some((v) => v.length);
  const current = j.workflowVersion === 2;
  const plan = j.confirmedSchedule || j.proposedSchedule;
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
  const next = nextJob(j, brand);
  const waiting = nextJob(j, !brand);
  function repeatOrder() {
    type Item = { name: string; views: { label: string; count: number }[] };
    const products = new Map<string, Item>();
    for (const cut of j.cutDetails) {
      const item: Item = products.get(cut.productId) || {
        name: cut.product,
        views: [],
      };
      const view = item.views.find((v) => v.label === cut.view);
      if (view) view.count++;
      else item.views.push({ label: cut.view, count: 1 });
      products.set(cut.productId, item);
    }
    request({
      ...repeatStudio,
      repeat: {
        id: j.id,
        title: u.name,
        budget: j.budget,
        criteria: j.criteria,
        returnItem: j.returnState !== "반환 불필요",
        products: [...products.values()],
      },
    });
  }
  const stages = [
    "견적 문의",
    "제품 전달",
    "테스트 촬영",
    "본 촬영",
    "검수",
    "납품 완료",
  ];
  if (current) stages.push("정산");
  const step =
    st === "완료"
      ? j.settlement?.state === "정산 완료"
        ? 6
        : 5
      : inState("납품 검수", "수정 요청", "수정비 검토", "수정비 협의")
        ? 4
        : inState("본 촬영", "일정 검토", "일정 확정")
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
        {j.title} <em>{displayStage(st)}</em>
      </h2>
      {j.selectedBid && (
        <details className="boardNotice">
          <summary>
            공개프로젝트 선정 · {j.selectedBid.kind} · 지원 견적{" "}
            {won(j.selectedBid.budget)}
          </summary>
          <p>
            지원 당시 제안이며, 확정 조건은 프로젝트 견적서를 기준으로 합니다.
          </p>
          <p>
            테스트 촬영 {j.selectedBid.sample} · 납기 {j.selectedBid.due}
          </p>
          <p>{j.selectedBid.scope}</p>
        </details>
      )}
      {(next || waiting) && (
        <div className="flowNotice">
          <b>
            {next ? "내가 할 일" : (brand ? "작업자" : "브랜드") + " 응답 대기"}
          </b>
          　{next || waiting}
          {plan?.due && (
            <small>
              {" "}
              · {j.confirmedSchedule ? "확정" : "제안"} 납기 {plan.due}
            </small>
          )}
        </div>
      )}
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
            <h3>{displayStage(st)}</h3>
            {plan && (
              <div className="planSummary">
                <b>{j.confirmedSchedule ? "확정 일정" : "작업자 제안 일정"}</b>
                <p>
                  본 촬영 {plan.shoot} · 최종 납기 {plan.due}
                </p>
              </div>
            )}
            {current &&
              inState(
                "납품 검수",
                "수정 요청",
                "수정비 검토",
                "수정비 협의",
              ) && (
                <p>
                  작업본 수정 {j.revisionCount || 0}회 · 첫 회 무료, 2회부터
                  비용 협의 후 진행합니다.
                </p>
              )}
            {j.proposedFee && (
              <p>
                추가 수정비 {won(j.proposedFee.amount)} · {j.proposedFee.reason}
              </p>
            )}
            {zip && inState("수정비 검토", "수정비 협의") && (
              <p>수정 요청 · {j.deliveries.at(-1).note}</p>
            )}
            {studio && !zip && inState("본 촬영", "수정 요청") && (
              <WorkOrderDownload
                jobId={j.id}
                active={Boolean(u.active)}
                hasCuts={Boolean(j.cutDetails?.length)}
                run={run}
              />
            )}
            {(!zip || st === "수정비 협의") && last.note && (
              <p className="warn">
                {last.by} · {eventNote(last)}
              </p>
            )}
            {studio && inState("견적 요청", "재견적 요청") ? (
              <>
                <QuoteForm job={j} form={form} act={act} />
                <details>
                  <summary>의뢰 반려</summary>
                  {note("decline", "반려")}
                </details>
              </>
            ) : brand && inState("견적 요청", "재견적 요청") ? (
              <>
                <p>작업자의 견적 회신을 기다리고 있습니다.</p>
                {button("cancel", "의뢰 철회", "soft")}
              </>
            ) : brand && st == "견적 검토" ? (
              <>
                <div className="quoteValue">
                  최신 견적 v{j.quotes.length}
                  <strong>{won(sum(q))}</strong>
                </div>
                <p>희망 견적 {budgetLabel(j.budget)}</p>
                {Object.keys(requestDates).map((k) => (
                  <p key={k} className="between">
                    {requestDates[k]}
                    <b>{j[k] === q[k] ? q[k] : j[k] + " → " + q[k]}</b>
                  </p>
                ))}
                <p>{q.terms}</p>
                {current && (
                  <p>
                    본 촬영일과 최종 납기는 테스트 촬영 승인 후 확정합니다.
                    작업본 수정은 첫 회 무료이며, 2회부터 추가비용을 협의합니다.
                  </p>
                )}
                <div className="actions">
                  {button("approve", "테스트 일정·견적 확정")}
                  {button("cancel", "견적 반려 후 철회", "soft")}
                </div>
                {note("change", "견적 변경 요청")}
              </>
            ) : brand && inState("거절", "철회") ? (
              <button className="primary" onClick={() => request()}>
                다른 작업자에게 의뢰
              </button>
            ) : brand && st == "제품 전달 대기" ? (
              <form
                onSubmit={form((b) => {
                  if (!!b.carrier.trim() !== !!b.tracking.trim())
                    throw Error("택배사와 운송장 번호를 함께 입력하세요.");
                  return act("send", j, {
                    carrier: b.carrier.trim(),
                    tracking: b.tracking.trim(),
                  });
                })}
              >
                <p>직접 전달하거나 배송 정보가 없으면 두 칸을 비워 두세요.</p>
                <div className="fields two">
                  <Field
                    name="carrier"
                    label="택배사 (선택)"
                    required={false}
                    maxLength={40}
                  />
                  <Field
                    name="tracking"
                    label="운송장 번호 (선택)"
                    required={false}
                    maxLength={40}
                  />
                </div>
                <button className="primary">제품 전달 완료</button>
              </form>
            ) : studio && st == "제품 수령 대기" ? (
              button("receive", "제품 상태 확인 · 수령 완료")
            ) : studio && inState("샘플 촬영", "샘플 수정") ? (
              <form
                onSubmit={form(async (b) =>
                  act("sample", j, { photo: await upload(b.file, j.id) }),
                )}
              >
                {file("file", "테스트 촬영본 · JPG/PNG 12MB 이하")}
                <button className="primary">테스트 촬영본 제출</button>
              </form>
            ) : brand && st == "샘플 검토" ? (
              <>
                {picture(sample.photo, "테스트 촬영본")}
                <p>{j.criteria}</p>
                {!reviewEnabled && (
                  <p className="warn">
                    구독 복구 후 테스트 촬영본을 검수할 수 있습니다.
                  </p>
                )}
                {button(
                  "accept",
                  "테스트 촬영 승인",
                  "primary",
                  !reviewEnabled,
                )}
                {note("retry", "테스트 재촬영 요청", -1, !reviewEnabled)}
              </>
            ) : studio && current && st === "샘플 승인" ? (
              <ScheduleForm job={j} form={form} act={act} />
            ) : brand && st === "일정 검토" ? (
              <>
                {button("confirmSchedule", "본 촬영일·납기 확정")}
                {note("changeSchedule", "일정 변경 요청")}
              </>
            ) : studio && inState("샘플 승인", "일정 확정") ? (
              button("start", "본 촬영 시작")
            ) : studio && st === "수정비 협의" ? (
              <RevisionFee job={j} form={form} act={act} />
            ) : brand && st === "수정비 검토" ? (
              <>
                {button("approveFee", "수정비 승인")}
                {note("changeFee", "수정비 변경 요청")}
              </>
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
                  : (brand ? "작업자" : "브랜드") +
                    "의 처리를 기다리고 있습니다."}
              </p>
            )}
          </div>
          {j.settlement && <Settlement job={j} brand={brand} button={button} />}
          {st === "완료" && (j.feedback || (brand && u.active)) && (
            <section className="panel">
              <h3>촬영 후기</h3>
              {j.feedback ? (
                <>
                  <p>
                    {"★".repeat(j.feedback.stars)} · {j.feedback.date}
                  </p>
                  <p>{j.feedback.body}</p>
                  {brand && (
                    <button
                      className="soft"
                      onClick={() => {
                        if (confirm("공개된 후기를 삭제할까요?"))
                          run(() => act("removeRating", j));
                      }}
                    >
                      후기 삭제
                    </button>
                  )}
                </>
              ) : (
                <form
                  onSubmit={form((b) =>
                    act("rateStudio", j, {
                      stars: Number(b.stars),
                      body: b.body,
                      publish: b.publish === "on",
                    }),
                  )}
                >
                  <label>
                    만족도
                    <select name="stars" defaultValue="" required>
                      <option value="" disabled>
                        별점 선택
                      </option>
                      {[5, 4, 3, 2, 1].map((n) => (
                        <option key={n} value={n}>
                          {"★".repeat(n)} · {n}점
                        </option>
                      ))}
                    </select>
                  </label>
                  <Field
                    type="area"
                    name="body"
                    label="촬영 후기 (300자 이내)"
                    maxLength={300}
                    placeholder="작업 결과와 소통은 어땠나요? 연락처나 미공개 제품 정보는 빼 주세요."
                  />
                  <label className="ratingConsent">
                    <input type="checkbox" name="publish" required />
                    작업자 상세 페이지에 별점과 내용을 익명으로 공개할게요.
                  </label>
                  <button className="soft">후기 등록</button>
                </form>
              )}
            </section>
          )}
          {j.files[0].length > 0 && (
            <Inspection
              key={j.id + "-" + j.events.length}
              job={j}
              brand={brand}
              reviewEnabled={reviewEnabled}
              view={view}
              decide={(index, approve, note, point) =>
                run(() =>
                  act(approve ? "pass" : "reject", j, { index, note, point }),
                )
              }
            />
          )}
          {j.samples.length > 0 && (
            <div className="panel">
              <h3>테스트 촬영 이력</h3>
              {j.samples.map((a, i) => (
                <div key={i}>
                  {picture(
                    a.photo,
                    "v" + (i + 1) + " · " + displayStage(a.result || "검토 중"),
                  )}
                  <p>{a.note}</p>
                </div>
              ))}
            </div>
          )}
        </div>
        <aside>
          {repeatStudio && st === "완료" && !!j.cutDetails?.length && (
            <div className="panel">
              <h3>같은 작업자에게 다시 의뢰</h3>
              <p>
                품목과 희망 견적, 촬영 가이드를 복사해요. 일정은 새로
                선택하세요.
              </p>
              <button className="soft" onClick={repeatOrder}>
                이전 조건으로 새 의뢰
              </button>
            </div>
          )}
          {j.shipment && (
            <div className="panel">
              <h3>제품 배송 정보</h3>
              <p>
                {j.shipment.carrier} · {j.shipment.tracking}
              </p>
            </div>
          )}
          {sample?.result == "샘플 승인" && (
            <div className="panel">
              {picture(sample.photo, "승인 테스트 촬영본")}
            </div>
          )}
          {j.quotes
            .slice()
            .reverse()
            .map((v, i) => (
              <details key={i} className="panel" open={!i}>
                <summary>
                  견적 v{j.quotes.length - i} · {won(sum(v))}
                </summary>
                {Object.entries({ ...requestDates, ...costs }).map(([k, l]) => (
                  <p key={k} className="between">
                    {l}
                    <b>{k in costs ? won(v[k]) : v[k]}</b>
                  </p>
                ))}
                {v.otherReason && <p>기타 추가비용 사유 · {v.otherReason}</p>}
                {v.shoot && <p>이전 견적 본 촬영일 · {v.shoot}</p>}
                <p>{v.terms}</p>
              </details>
            ))}
          <div className="panel">
            <h3>의뢰 내용</h3>
            <p>
              {j.brand} → {j.studio}
            </p>
            <p>{j.cuts.join(" · ")}</p>
            <b>촬영 가이드</b>
            <p className="studioBio">{j.criteria}</p>
            <p>{j.returnState}</p>
            <p>희망 견적　{budgetLabel(j.budget)}</p>
            {Object.keys(requestDates).map((k) => (
              <p className="between" key={k}>
                {requestDates[k]} <b>{j[k]}</b>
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
                    {displayStage(e.status)} {eventNote(e)}
                </p>
              ))}
          </div>
        </aside>
      </div>
    </section>
  );
}
