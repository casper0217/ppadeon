import { useEffect, useState } from "react";
import { ArrowRight, ImagePlus, MapPin, X } from "lucide-react";
import { ServicePrices, startingPrice } from "../components/ServicePrices";
import { genders, groups } from "../components/Category";
import { Field, won } from "../components/fields";
import { categoriesOf, worksOf } from "../components/studio";
import "../styles/preview.css";

type Item = { path?: string; file?: File; category?: string; shot?: string };
const MIN_PHOTOS = 5;
const MAX_PHOTOS = 12;
const lines = (value) =>
  String(value)
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
const whole = (value) => (value === "" ? null : Number(value));
function Preview({ item }: { item: Item }) {
  const [url, setUrl] = useState(item.path);
  useEffect(() => {
    if (!item.file) {
      setUrl(item.path);
      return;
    }
    const local = URL.createObjectURL(item.file);
    setUrl(local);
    return () => URL.revokeObjectURL(local);
  }, [item]);
  return <img src={url} alt="포트폴리오 사진" />;
}

type Rate = {
  specialty: string;
  price: string;
  unit: string;
  maxCuts: number;
  tags: string;
};
/** #심플 #모던 또는 쉼표로 적은 해시태그를 나눈다. */
const tagsOf = (value: string) => [
  ...new Set(
    value
      .split(/[#,\s]+/)
      .map((tag) => tag.trim())
      .filter(Boolean),
  ),
];

export function Profile({ u, cats, options, preview, save, run, busy }) {
  const [photos, update] = useState<Item[]>(() =>
    u.cover
      ? worksOf(u).map(({ src, category, shot }) => ({
          path: src,
          category,
          shot,
        }))
      : [],
  );
  const [kinds, setKinds] = useState<string[]>(() =>
    categoriesOf(u).filter((c) => cats.includes(c)),
  );
  // 선택에서 빠진 종류가 붙은 사진은 첫 번째 종류로 되돌린다.
  const kindOf = (item: Item) =>
    item.category && kinds.includes(item.category) ? item.category : kinds[0];
  const [error, message] = useState("");
  const [bio, setBio] = useState(u.bio || "");
  const [rates, setRates] = useState<Rate[]>(() =>
    (u.services || [])
      .filter((r) => options.specialties.includes(r.specialty))
      .map((r) => ({
        ...r,
        price: String(r.price),
        maxCuts: r.maxCuts || options.maxCuts,
        tags: (r.tags || []).map((tag) => "#" + tag).join(" "),
      })),
  );
  const shotOf = (item: Item) =>
    rates.some((r) => r.specialty === item.shot)
      ? item.shot
      : rates[0]?.specialty;
  const [tiers, setTiers] = useState<{ min: string; percent: string }[]>(() =>
    (u.discounts || []).map((t) => ({
      min: String(t.min),
      percent: String(t.percent),
    })),
  );
  function toggle(specialty: string, selected: boolean) {
    message("");
    if (!selected)
      return setRates(rates.filter((r) => r.specialty !== specialty));
    setRates([
      ...rates,
      {
        specialty,
        price: String(options.prices[specialty]),
        unit: "컷",
        maxCuts: options.maxCuts,
        tags: "",
      },
    ]);
  }
  function change(key: string, patch: Partial<Rate>) {
    setRates(rates.map((r) => (r.specialty === key ? { ...r, ...patch } : r)));
  }
  return (
    <section className="portfolio">
      <h2>{u.cover ? "입점 정보 관리" : "스튜디오 입점 등록"}</h2>
      <p>
        {options.reviewEnabled
          ? "저장하면 심사를 요청합니다. 수정 시에도 승인 전까지 검색과 신규 의뢰가 중단됩니다."
          : "저장하면 브랜드가 스튜디오를 검색하고 촬영을 의뢰할 수 있습니다."}
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const values = Object.fromEntries(new FormData(e.currentTarget));
          if (bio.length > 300)
            return message("소개글은 300자 이내로 줄여 주세요.");
          if (!String(values.activityName).trim() || !bio.trim())
            return message("활동명과 소개글을 입력하세요.");
          if (!kinds.length)
            return message("촬영 분류를 한 개 이상 선택하세요.");
          if (!rates.length) return message("컷 상품을 한 개 이상 선택하세요.");
          if (
            rates.some(
              (r) =>
                tagsOf(r.tags).length > 6 ||
                tagsOf(r.tags).some((tag) => tag.length > 20),
            )
          )
            return message("해시태그는 상품마다 6개, 20자 이내로 입력하세요.");
          if (photos.length < MIN_PHOTOS)
            return message(
              `포트폴리오 사진을 ${MIN_PHOTOS}장 이상 등록하세요. 지금은 ${photos.length}장입니다.`,
            );
          const discounts = tiers
            .map((t) => ({ min: Number(t.min), percent: Number(t.percent) }))
            .sort((a, b) => a.min - b.min);
          if (
            discounts.some(
              (t, i) =>
                i > 0 &&
                (t.min === discounts[i - 1].min ||
                  t.percent <= discounts[i - 1].percent),
            )
          )
            return message("컷 수가 많은 구간일수록 할인율을 높게 입력하세요.");
          message("");
          run(() =>
            save(
              {
                ...values,
                city: String(values.city).trim(),
                categories: kinds,
                services: rates.map((r) => ({ ...r, tags: tagsOf(r.tags) })),
                discounts,
                detail: String(values.detail).trim(),
                process: lines(values.process),
                includes: lines(values.includes),
                extras: lines(values.extras),
                prep: lines(values.prep),
                prepDays: whole(values.prepDays),
                testDays: whole(values.testDays),
                editDays: whole(values.editDays),
                leadDays: ["prepDays", "testDays", "editDays"].some(
                  (k) => values[k] === "",
                )
                  ? null
                  : Number(values.prepDays) +
                    Number(values.testDays) +
                    Number(values.editDays),
                revisions: whole(values.revisions),
                minCuts: whole(values.minCuts),
              },
              photos.map((item) => ({
                ...item,
                category: kindOf(item),
                shot: shotOf(item),
              })),
            ),
          );
        }}
      >
        <div className="panel">
          <h3>
            <small>01</small> 입점 활동명
          </h3>
          <input
            required
            aria-label="입점 활동명"
            name="activityName"
            maxLength={40}
            defaultValue={options.activityName}
            placeholder="예) 스튜디오 온도"
          />
          <p>사업자명은 제외하고 브랜드에 공개할 이름만 입력하세요.</p>
          <h3>
            촬영 분류 <span>복수 선택 가능</span>
          </h3>
          <div className="kindPicker">
            {groups.map((group) => (
              <fieldset key={group}>
                <legend>{group}</legend>
                {genders.map((gender) => {
                  const kind = `${group} ${gender}`;
                  return (
                    <label key={kind}>
                      <input
                        type="checkbox"
                        aria-label={kind}
                        checked={kinds.includes(kind)}
                        onChange={(e) => {
                          message("");
                          setKinds(
                            e.target.checked
                              ? [...kinds, kind]
                              : kinds.filter((k) => k !== kind),
                          );
                        }}
                      />
                      {gender}
                    </label>
                  );
                })}
              </fieldset>
            ))}
            <fieldset>
              <legend>키즈</legend>
              <label>
                <input
                  type="checkbox"
                  aria-label="키즈"
                  checked={kinds.includes("키즈")}
                  onChange={(e) => {
                    message("");
                    setKinds(
                      e.target.checked
                        ? [...kinds, "키즈"]
                        : kinds.filter((k) => k !== "키즈"),
                    );
                  }}
                />
                전체
              </label>
            </fieldset>
          </div>
          <div>
            <Field
              label="활동 지역 (선택)"
              name="city"
              required={false}
              placeholder="예) 서울 성동구"
              maxLength={40}
              value={u.city}
            />
          </div>
          <h3>
            <small>02</small> 컷 상품 <span>복수 선택 가능</span>
          </h3>
          <div className="specialties" role="group" aria-label="컷 상품">
            {options.specialties.map((s) => (
              <label key={s}>
                <input
                  type="checkbox"
                  checked={rates.some((r) => r.specialty === s)}
                  onChange={(e) => toggle(s, e.target.checked)}
                />
                {s}
              </label>
            ))}
          </div>
          <h3>
            <small>03</small> 스튜디오 소개글 <span>{bio.length} / 300자</span>
          </h3>
          <textarea
            aria-label="스튜디오 소개글"
            required
            name="bio"
            maxLength={300}
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            placeholder="촬영 스타일, 작업 방식, 서비스에 포함되는 내용을 소개해 주세요."
          />
        </div>
        <div className="panel">
          <h3>
            <small>04</small> 상품 가격과 옵션
          </h3>
          <p>
            컷당 가격과 1 SKU에 찍을 최대 컷 수, 상품을 설명하는 해시태그를
            입력하세요. 최종 견적은 의뢰별로 조율할 수 있습니다.
          </p>
          {!rates.length && (
            <div className="priceHint">
              컷 상품을 선택하면 가격을 입력할 수 있습니다.
              {!u.services && u.price > 0 && (
                <p>기존 시작 가격 {won(u.price)}</p>
              )}
            </div>
          )}
          {rates.map(({ specialty, price, maxCuts, tags }) => (
            <div key={specialty} className="productEdit">
              <b>{specialty}</b>
              <label>
                컷당 가격(원)
                <input
                  aria-label={specialty + " 컷당 가격"}
                  type="text"
                  inputMode="numeric"
                  pattern="[1-9][0-9]{0,8}"
                  title="1원부터 999999999원까지 숫자로 입력하세요."
                  required
                  maxLength={9}
                  value={price}
                  onChange={(e) => change(specialty, { price: e.target.value })}
                />
              </label>
              <label>
                1 SKU 최대 컷 수
                <select
                  aria-label={specialty + " 최대 컷 수"}
                  value={maxCuts}
                  onChange={(e) =>
                    change(specialty, { maxCuts: Number(e.target.value) })
                  }
                >
                  {Array.from({ length: options.maxCuts }, (_, n) => (
                    <option key={n} value={n + 1}>
                      {n + 1}컷
                    </option>
                  ))}
                </select>
              </label>
              <label className="wideField">
                해시태그
                <input
                  aria-label={specialty + " 해시태그"}
                  maxLength={150}
                  placeholder="#심플 #깔끔한배경 #색감보정"
                  value={tags}
                  onChange={(e) => change(specialty, { tags: e.target.value })}
                />
              </label>
            </div>
          ))}
          <div className="between">
            <h3>
              <small>05</small> 포트폴리오 업로드
            </h3>
            <b>
              {photos.length} / {MAX_PHOTOS}
            </b>
          </div>
          <p>
            검색에 표시할 대표 사진을 선택하세요. 공개 가능한 JPG·PNG만 등록할
            수 있습니다. ({MIN_PHOTOS}~{MAX_PHOTOS}장, 장당 최대 12MB·3,200만
            화소)
          </p>
          <div className="galleryEdit">
            {photos.map((item, i) => (
              <div key={i}>
                <Preview item={item} />
                {kinds.length > 1 && (
                  <select
                    aria-label={"사진 " + (i + 1) + " 촬영 분류"}
                    value={kindOf(item)}
                    onChange={(e) =>
                      update(
                        photos.map((p, n) =>
                          n === i ? { ...p, category: e.target.value } : p,
                        ),
                      )
                    }
                  >
                    {kinds.map((k) => (
                      <option key={k}>{k}</option>
                    ))}
                  </select>
                )}
                {rates.length > 1 && (
                  <select
                    aria-label={"사진 " + (i + 1) + " 컷 상품"}
                    value={shotOf(item)}
                    onChange={(e) =>
                      update(
                        photos.map((p, n) =>
                          n === i ? { ...p, shot: e.target.value } : p,
                        ),
                      )
                    }
                  >
                    {rates.map((r) => (
                      <option key={r.specialty}>{r.specialty}</option>
                    ))}
                  </select>
                )}
                <button
                  className="remove"
                  type="button"
                  aria-label={"사진 " + (i + 1) + " 제외"}
                  onClick={() => update(photos.filter((_, n) => n !== i))}
                >
                  <X size={16} />
                </button>
                {i === 0 ? (
                  <em>대표 사진</em>
                ) : (
                  <button
                    type="button"
                    className="setcover"
                    onClick={() =>
                      update([item, ...photos.filter((_, n) => n !== i)])
                    }
                  >
                    대표로 설정
                  </button>
                )}
              </div>
            ))}
            {photos.length < MAX_PHOTOS && (
              <label>
                <ImagePlus />
                사진 추가
                <input
                  type="file"
                  accept="image/jpeg,image/png"
                  multiple
                  onChange={(e) => {
                    const more = Array.from(e.target.files || []);
                    e.target.value = "";
                    if (more.length + photos.length > MAX_PHOTOS)
                      return message(
                        `사진은 최대 ${MAX_PHOTOS}장까지 등록할 수 있습니다.`,
                      );
                    if (
                      more.some(
                        (f) =>
                          f.size > 12000000 ||
                          !["image/jpeg", "image/png"].includes(f.type),
                      )
                    )
                      return message("JPG·PNG 형식과 용량을 확인하세요.");
                    update([...photos, ...more.map((file) => ({ file }))]);
                    message("");
                  }}
                />
              </label>
            )}
          </div>
          <div className="pageEdit">
            <h3>
              <small>06</small> 스튜디오 페이지 정보 <span>선택 입력</span>
            </h3>
            <p>
              의뢰 전에 브랜드가 궁금해하는 내용입니다. 전용 페이지에
              표시됩니다.
            </p>
            <div className="numbers">
              <Field
                label="도착~테스트(영업일)"
                name="prepDays"
                type="number"
                min={0}
                max={20}
                required={false}
                value={u.prepDays ?? ""}
              />
              <Field
                label="테스트~촬영(영업일)"
                name="testDays"
                type="number"
                min={1}
                max={20}
                required={false}
                value={u.testDays ?? ""}
              />
              <Field
                label="촬영~납품(영업일)"
                name="editDays"
                type="number"
                min={1}
                max={30}
                required={false}
                value={u.editDays ?? ""}
              />
              <Field
                label="무료 수정(회)"
                name="revisions"
                type="number"
                min={0}
                max={10}
                required={false}
                value={u.revisions ?? ""}
              />
              <Field
                label="최소 컷 수"
                name="minCuts"
                type="number"
                min={1}
                max={30}
                required={false}
                value={u.minCuts ?? ""}
              />
            </div>
            <div role="group" aria-label="수량 할인">
              <p>수량 할인 (최대 4구간, 한 의뢰에 30컷까지)</p>
              {tiers.map((tier, i) => (
                <div className="tier" key={i}>
                  <input
                    type="number"
                    required
                    min={2}
                    max={30}
                    aria-label={"할인 " + (i + 1) + " 최소 컷 수"}
                    value={tier.min}
                    onChange={(e) =>
                      setTiers(
                        tiers.map((t, n) =>
                          n === i ? { ...t, min: e.target.value } : t,
                        ),
                      )
                    }
                  />
                  컷 이상
                  <input
                    type="number"
                    required
                    min={1}
                    max={50}
                    aria-label={"할인 " + (i + 1) + " 할인율"}
                    value={tier.percent}
                    onChange={(e) =>
                      setTiers(
                        tiers.map((t, n) =>
                          n === i ? { ...t, percent: e.target.value } : t,
                        ),
                      )
                    }
                  />
                  % 할인
                  <button
                    type="button"
                    aria-label={"할인 " + (i + 1) + " 삭제"}
                    onClick={() => setTiers(tiers.filter((_, n) => n !== i))}
                  >
                    <X size={16} />
                  </button>
                </div>
              ))}
              {tiers.length < 4 && (
                <button
                  type="button"
                  className="soft"
                  onClick={() => setTiers([...tiers, { min: "", percent: "" }])}
                >
                  할인 구간 추가
                </button>
              )}
            </div>
            <Field
              type="area"
              label="촬영 상세 설명"
              name="detail"
              required={false}
              maxLength={1000}
              rows={4}
              value={u.detail}
            />
            {[
              ["process", "작업 방식 (한 줄에 한 단계, 8줄까지)"],
              ["includes", "기본 포함 (한 줄에 하나, 8줄까지)"],
              ["extras", "별도 비용 (한 줄에 하나, 8줄까지)"],
              ["prep", "제품 보내기 전 안내 (한 줄에 하나, 8줄까지)"],
            ].map(([name, label]) => (
              <Field
                key={name}
                type="area"
                label={label}
                name={name}
                required={false}
                rows={4}
                value={(u[name as string] || []).join("\n")}
              />
            ))}
          </div>
          {error && (
            <p role="alert" className="warn">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {busy
              ? "저장 중…"
              : options.reviewEnabled
                ? "저장하고 심사 요청"
                : "저장하고 공개하기"}
          </button>{" "}
          {u.cover && (
            <button type="button" className="soft" onClick={preview}>
              공개 페이지 보기
            </button>
          )}
        </div>
      </form>
    </section>
  );
}

function TrialQuote({ studio }) {
  const [service, choose] = useState(0);
  const [count, change] = useState(String(studio.minimum));
  const [date, schedule] = useState("");
  const [confirmed, confirm] = useState(false);
  const rate = studio.services[service];
  const valid =
    Number.isInteger(+count) && +count >= studio.minimum && +count <= 500;
  const today = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Seoul",
  }).format(new Date());
  const delivery = new Date(date + "T00:00:00Z");
  delivery.setUTCDate(delivery.getUTCDate() + studio.days);
  const ready =
    valid &&
    date >= today &&
    date <= "2099-12-31" &&
    !isNaN(delivery.valueOf());
  return (
    <section className="trialQuote" onChange={() => confirm(false)}>
      <h3>견적 · 일정 체험</h3>
      <label>
        촬영 방식
        <select value={service} onChange={(e) => choose(+e.target.value)}>
          {studio.services.map((r, i) => (
            <option key={i} value={i}>
              {r.specialty} · {won(r.price)} / {r.unit}
            </option>
          ))}
        </select>
      </label>
      <label>
        수량 (최소 {studio.minimum}
        {rate.unit})
        <input
          type="number"
          min={studio.minimum}
          max="500"
          value={count}
          onChange={(e) => change(e.target.value)}
        />
      </label>
      <label>
        희망 촬영일
        <input
          type="date"
          min={today}
          max="2099-12-31"
          value={date}
          onChange={(e) => schedule(e.target.value)}
        />
      </label>
      <output aria-live="polite">
        {valid
          ? "예상 견적 " + won(rate.price * +count)
          : "수량을 확인해 주세요."}
      </output>
      <span>
        {ready
          ? "예상 납품일 " + delivery.toISOString().slice(0, 10)
          : "오늘 이후 날짜를 선택하세요. 촬영 후 " + studio.days + "일 소요"}
      </span>
      <button
        type="button"
        className="primary"
        disabled={!ready}
        onClick={() => confirm(true)}
      >
        모의 의뢰 확인
      </button>
      {confirmed && ready && (
        <p role="status">
          {studio.name} · {rate.specialty} {count}
          {rate.unit} · {date} 촬영 조건으로 체험을 마쳤습니다. 실제 의뢰나
          결제는 발생하지 않습니다.
        </p>
      )}
    </section>
  );
}

export function StudioDetail({ studio, request, view, viewer }) {
  const [current, pick] = useState<number>(studio.start || 0);
  const images = worksOf(studio).map((work) => work.src);
  return (
    <>
      <h2>
        {studio.name}{" "}
        {studio.isFictional && <small className="sampleBadge">가상 업체</small>}
      </h2>
      {studio.isFictional && (
        <p className="sampleInfo">
          체험용 프로필입니다. 사진은 촬영 스타일을 보여 주는 참고 이미지입니다.
        </p>
      )}
      <button className="detailCover" onClick={() => view(images[current])}>
        <img
          className="cover"
          src={images[current]}
          alt={studio.name + " 대표 작업"}
        />
      </button>
      {images.length > 1 && (
        <div className="thumbs">
          {images.map((src, i) => (
            <button
              key={src}
              aria-label={"작업 사진 " + (i + 1)}
              aria-pressed={i === current}
              onClick={() => pick(i)}
            >
              <img src={src} alt="" />
            </button>
          ))}
        </div>
      )}
      <p className="row">
        <MapPin size={16} />
        {[studio.city, ...categoriesOf(studio)].filter(Boolean).join(" · ")}
      </p>
      <p className="studioBio">
        {studio.bio ||
          categoriesOf(studio).join(", ") +
            " 제품의 특징을 살리는 스튜디오 촬영"}
      </p>
      <ServicePrices studio={studio} />
      {studio.isFictional ? (
        <TrialQuote studio={studio} />
      ) : viewer?.role === "admin" ? null : studio.isQA && !viewer?.isQA ? (
        <p className="sampleInfo">
          테스트 스튜디오입니다. QA 브랜드 계정으로만 의뢰할 수 있습니다.
        </p>
      ) : viewer?.isQA && !studio.isQA ? (
        <p className="sampleInfo">
          QA 계정은 테스트 스튜디오에만 의뢰할 수 있습니다.
        </p>
      ) : (
        <div className="between">
          <h3>{startingPrice(studio)}</h3>
          <button className="primary" onClick={() => request(studio)}>
            촬영 의뢰하기 <ArrowRight size={15} />
          </button>
        </div>
      )}
    </>
  );
}
