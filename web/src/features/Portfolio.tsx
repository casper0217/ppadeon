import { useEffect, useState } from "react";
import { ArrowRight, ImagePlus, MapPin, X } from "lucide-react";
import { ServicePrices, startingPrice } from "../components/ServicePrices";
import { Field, won } from "../components/fields";
import { categoriesOf, worksOf } from "../components/studio";
import "../styles/preview.css";

type Item = { path?: string; file?: File; category?: string };
const MAX_CATEGORIES = 3;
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

type Rate = { specialty: string; price: string; unit: string };

export function Profile({ u, cats, options, save, run, busy }) {
  const [photos, update] = useState<Item[]>(() =>
    u.cover
      ? worksOf(u).map(({ src, category }) => ({ path: src, category }))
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
    (u.services || []).map((r) => ({ ...r, price: String(r.price) })),
  );
  function toggle(specialty: string, selected: boolean) {
    message("");
    if (!selected)
      return setRates(rates.filter((r) => r.specialty !== specialty));
    setRates([
      ...rates,
      { specialty, price: "", unit: specialty.endsWith("컷") ? "컷" : "건" },
    ]);
  }
  function change(key: string, patch: Partial<Rate>) {
    setRates(rates.map((r) => (r.specialty === key ? { ...r, ...patch } : r)));
  }
  return (
    <section className="portfolio">
      <h2>{u.cover ? "입점 정보 관리" : "스튜디오 입점 등록"}</h2>
      <p>{options.reviewEnabled ? "저장하면 심사를 요청합니다. 수정 시에도 승인 전까지 검색과 신규 의뢰가 중단됩니다." : "저장하면 브랜드가 스튜디오를 검색하고 촬영을 의뢰할 수 있습니다."}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const values = Object.fromEntries(new FormData(e.currentTarget));
          if (bio.length > 300)
            return message("소개글은 300자 이내로 줄여 주세요.");
          if (!String(values.activityName).trim() || !bio.trim())
            return message("활동명과 소개글을 입력하세요.");
          if (!kinds.length)
            return message("촬영하는 의류를 한 가지 이상 선택하세요.");
          if (!rates.length)
            return message("전문 분야를 한 개 이상 선택하세요.");
          if (!photos.length)
            return message("포트폴리오 사진을 한 장 이상 등록하세요.");
          message("");
          run(() =>
            save(
              {
                ...values,
                city: String(values.city).trim(),
                categories: kinds,
                services: rates,
              },
              photos.map((item) => ({ ...item, category: kindOf(item) })),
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
            촬영하는 의류{" "}
            <span>
              {kinds.length} / {MAX_CATEGORIES}종 선택
            </span>
          </h3>
          <div
            className="specialties clothing"
            role="group"
            aria-label="촬영하는 의류"
          >
            {cats.map((c) => (
              <label key={c}>
                <input
                  type="checkbox"
                  checked={kinds.includes(c)}
                  disabled={
                    !kinds.includes(c) && kinds.length >= MAX_CATEGORIES
                  }
                  onChange={(e) => {
                    message("");
                    setKinds(
                      e.target.checked
                        ? [...kinds, c]
                        : kinds.filter((k) => k !== c),
                    );
                  }}
                />
                {c}
              </label>
            ))}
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
            <small>02</small> 전문 분야 <span>복수 선택 가능</span>
          </h3>
          <div className="specialties" role="group" aria-label="전문 분야">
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
            <small>04</small> 서비스 판매 금액
          </h3>
          <p>
            분야별로 단가를 입력하세요. 최종 견적은 의뢰별로 조율할 수 있습니다.
          </p>
          {!rates.length && (
            <div className="priceHint">
              전문 분야를 선택하면 금액을 입력할 수 있습니다.
              {!u.services && u.price > 0 && (
                <p>기존 시작 가격 {won(u.price)}</p>
              )}
            </div>
          )}
          {rates.map(({ specialty, price, unit }) => (
            <div key={specialty} className="rateEdit">
              <b>{specialty}</b>
              <div>
                <input
                  aria-label={specialty + " 판매 금액"}
                  type="text"
                  inputMode="numeric"
                  pattern="[1-9][0-9]{0,8}"
                  title="1원부터 999999999원까지 숫자로 입력하세요."
                  required
                  maxLength={9}
                  placeholder="금액"
                  value={price}
                  onChange={(e) => change(specialty, { price: e.target.value })}
                />
                <span>원</span>
              </div>
              <select
                aria-label={specialty + " 가격 단위"}
                value={unit}
                onChange={(e) => change(specialty, { unit: e.target.value })}
              >
                {options.units.map((n) => (
                  <option key={n} value={n}>
                    1{n}당
                  </option>
                ))}
              </select>
            </div>
          ))}
          <div className="between">
            <h3>
              <small>05</small> 포트폴리오 업로드
            </h3>
            <b>{photos.length} / 6</b>
          </div>
          <p>
            검색에 표시할 대표 사진을 선택하세요. 공개 가능한 JPG·PNG만 등록할
            수 있습니다. (1~6장, 장당 최대 12MB·3,200만 화소)
          </p>
          <div className="galleryEdit">
            {photos.map((item, i) => (
              <div key={i}>
                <Preview item={item} />
                {kinds.length > 1 && (
                  <select
                    aria-label={"사진 " + (i + 1) + " 의류 종류"}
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
            {photos.length < 6 && (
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
                    if (more.length + photos.length > 6)
                      return message("사진은 최대 6장까지 등록할 수 있습니다.");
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
          {error && (
            <p role="alert" className="warn">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {busy ? "저장 중…" : options.reviewEnabled ? "저장하고 심사 요청" : "저장하고 공개하기"}
          </button>{" "}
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
  const valid = Number.isInteger(+count) && +count >= studio.minimum && +count <= 500;
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date());
  const delivery = new Date(date + "T00:00:00Z");
  delivery.setUTCDate(delivery.getUTCDate() + studio.days);
  const ready = valid && date >= today && date <= "2099-12-31" && !isNaN(delivery.valueOf());
  return (
    <section className="trialQuote" onChange={() => confirm(false)}>
      <h3>견적 · 일정 체험</h3>
      <label>촬영 방식
        <select value={service} onChange={e => choose(+e.target.value)}>
          {studio.services.map((r, i) => <option key={i} value={i}>{r.specialty} · {won(r.price)} / {r.unit}</option>)}
        </select>
      </label>
      <label>수량 (최소 {studio.minimum}{rate.unit})
        <input type="number" min={studio.minimum} max="500" value={count} onChange={e => change(e.target.value)} />
      </label>
      <label>희망 촬영일
        <input type="date" min={today} max="2099-12-31" value={date} onChange={e => schedule(e.target.value)} />
      </label>
      <output aria-live="polite">{valid ? "예상 견적 " + won(rate.price * +count) : "수량을 확인해 주세요."}</output>
      <span>{ready ? "예상 납품일 " + delivery.toISOString().slice(0, 10) : "오늘 이후 날짜를 선택하세요. 촬영 후 " + studio.days + "일 소요"}</span>
      <button type="button" className="primary" disabled={!ready} onClick={() => confirm(true)}>모의 의뢰 확인</button>
      {confirmed && ready && <p role="status">{studio.name} · {rate.specialty} {count}{rate.unit} · {date} 촬영 조건으로 체험을 마쳤습니다. 실제 의뢰나 결제는 발생하지 않습니다.</p>}
    </section>
  );
}

export function StudioDetail({ studio, request, view, viewer }) {
  const [current, pick] = useState<number>(studio.start || 0);
  const images = worksOf(studio).map((work) => work.src);
  return (
    <>
      <h2>{studio.name} {studio.isFictional && <small className="sampleBadge">가상 업체</small>}</h2>
      {studio.isFictional && <p className="sampleInfo">체험용 프로필입니다. 사진은 촬영 스타일을 보여 주는 참고 이미지입니다.</p>}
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
      {studio.isFictional ? <TrialQuote studio={studio} /> : viewer?.role === "admin" ? null :
        (studio.isQA && !viewer?.isQA) ? <p className="sampleInfo">테스트 스튜디오입니다. QA 브랜드 계정으로만 의뢰할 수 있습니다.</p> :
        (viewer?.isQA && !studio.isQA) ? <p className="sampleInfo">QA 계정은 테스트 스튜디오에만 의뢰할 수 있습니다.</p> : <div className="between">
        <h3>{startingPrice(studio)}</h3>
        <button className="primary" onClick={() => request(studio)}>
          촬영 의뢰하기 <ArrowRight size={15} />
        </button>
      </div>}
    </>
  );
}
