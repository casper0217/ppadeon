import { useState, useEffect, useRef } from "react";
import {
  ArrowRight,
  ArrowLeft,
  Camera,
  CalendarDays,
  Check,
  ImagePlus,
  MessagesSquare,
  X,
} from "lucide-react";
import { clearDraft, readDraft, writeDraft } from "../components/tabDraft";
import choices from "../../backend/freelance.json";
import { categories } from "../components/Category";
import { CUTS, worksOf, cutIn } from "../components/studio";
import { won } from "../components/fields";
import { PORTFOLIO_BYTES } from "../api";
import "../styles/freelance.css";

const art = (code: string) => "/photos/samples/" + code + "_05_campaign.webp";
const benefits = [
  [Camera, "포트폴리오 공개", "브랜드에 내 작업을 보여줘요."],
  [CalendarDays, "조건을 보고 지원", "예산과 일정을 먼저 확인해요."],
  [MessagesSquare, "선정 후 1:1 채팅", "검수부터 납품까지 함께 관리해요."],
] as const;
function Benefits() {
  return (
    <div className="talentBenefits">
      {benefits.map(([Icon, title, body]) => (
        <div key={title}>
          <Icon size={22} />
          <div>
            <b>{title}</b>
            <span>{body}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

export function Talent({
  u,
  go,
  studios,
  openStudio,
  list,
  register,
  publish,
}) {
  const [filter, set] = useState("");
  const [region, place] = useState("");
  const [experience, level] = useState("");
  const [rate, cap] = useState("");
  const [active, onlyReady] = useState(false);
  const crew = studios.filter(
    (s) => s.memberType === "freelancer" && s.freelance,
  );
  const people = crew.filter(
    (s) =>
      (!region || s.city?.includes(region.trim())) &&
      (!experience || s.freelance.experience === experience) &&
      (!rate || s.price <= Number(rate)) &&
      (!active || s.freelance.available <= today()) &&
      (!filter || s.freelance?.group === filter),
  );
  const provider = u?.role === "studio";
  return (
    <section className="talent">
      <div className="talentLinks">
        <button onClick={() => go("freelance")}>
          빠던 <b>프리랜서</b>
        </button>
        <button onClick={() => go("creators")}>프리랜서 찾기</button>
        <button onClick={() => go("board")}>
          {u?.role === "brand" ? "내 공개프로젝트" : "일감 찾기"}
        </button>
        {!provider && <button onClick={publish}>공개프로젝트 등록</button>}
      </div>
      {!list && (
        <>
          <div className="talentHero">
            <div>
              <span className="talentEyebrow">PPADEON　 /　 FREELANCE</span>
              <h1>
                나의 작업을 보여주고
                <br />
                브랜드와 만나요
              </h1>
              <p>
                제품 촬영부터 스타일링, 사진 보정까지.
                <br />내 전문 분야와 일정에 맞는 공개프로젝트를 찾아보세요.
              </p>
              <button onClick={register}>
                {u?.memberType === "freelancer" && u.cover
                  ? "프로필 관리"
                  : "프리랜서 등록하기"}
                <ArrowRight size={18} />
              </button>
            </div>
            <div className="talentArt" aria-hidden="true">
              <img src={art("W01")} alt="" />
              <img src={art("A04")} alt="" />
              <img src={art("W05")} alt="" />
            </div>
          </div>
          <Benefits />
        </>
      )}
      <div className="talentList">
        <div>
          <h2>{list ? "프리랜서 찾기" : "함께할 프리랜서"}</h2>
          <select
            value={filter}
            onChange={(e) => set(e.target.value)}
            aria-label="직군 필터"
          >
            <option value="">전체 직군</option>
            {Object.keys(choices.jobs).map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </div>
        {crew.length > 0 && (
          <div className="flowTools">
            <input
              aria-label="활동 지역 검색"
              placeholder="지역"
              value={region}
              onChange={(e) => place(e.target.value)}
            />
            <select
              aria-label="경력 선택"
              value={experience}
              onChange={(e) => level(e.target.value)}
            >
              <option value="">전체 경력</option>
              {Array.from(
                new Set<string>(crew.map((s) => s.freelance.experience)),
              ).map((e) => (
                <option key={e}>{e}</option>
              ))}
            </select>
            <input
              type="number"
              min="1"
              placeholder="최대 단가 (원)"
              aria-label="최대 단가"
              value={rate}
              onChange={(e) => cap(e.target.value)}
            />
            <label>
              <input
                type="checkbox"
                checked={active}
                onChange={(e) => onlyReady(e.target.checked)}
              />{" "}
              현재 작업 가능
            </label>
            <button
              onClick={() => {
                set("");
                place("");
                level("");
                cap("");
                onlyReady(false);
              }}
            >
              초기화
            </button>
          </div>
        )}
        <div className="creatorCards">
          {people.map((s) => (
            <button key={s.id} onClick={() => openStudio(s)}>
              <img src={s.cover} alt={s.name + " 대표 작업"} loading="lazy" />
              <small>
                {s.freelance.team} · {s.freelance.duty} · {s.city}
              </small>
              <h3>{s.name}</h3>
              <span>
                {s.freelance.experience} ·{" "}
                {s.freelance.available <= today()
                  ? "현재 작업 가능"
                  : s.freelance.available + "부터 가능"}
              </span>
              <b>
                {s.services?.[0]?.unit}당 {won(s.price)}부터
              </b>
            </button>
          ))}
        </div>
        {!people.length && (
          <div className="creatorEmpty">
            <Camera />
            <p>
              {crew.length
                ? "조건에 맞는 프로필이 없어요."
                : "아직 공개된 프리랜서 프로필이 없어요."}
            </p>
            {!u && (
              <button className="soft" onClick={register}>
                내 프로필 등록하기
              </button>
            )}
            <button onClick={() => go("board")}>
              공개프로젝트 보기 <ArrowRight size={16} />
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
export function Professional({ studio }) {
  const f = studio.freelance;
  if (!f) return null;
  return (
    <div className="professional">
      <strong>프리랜서 · {f.duty}</strong>
      <p>
        {[f.team, f.affiliation, f.experience, f.workplace, f.schedule]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <p>
        {f.available <= today() ? "현재 작업 가능" : f.available + "부터 가능"}
      </p>
    </div>
  );
}
const today = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });
const steps = ["기본 정보", "작업 조건", "경력과 소개", "포트폴리오"];
type Shot = { path?: string; file?: File; shot: string; category: string };
function Preview({ image }: { image: Shot }) {
  const [src, show] = useState(image.path);
  useEffect(() => {
    if (!image.file) {
      show(image.path);
      return;
    }
    const url = URL.createObjectURL(image.file);
    show(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);
  return <img src={src} alt="등록할 작업 사진" />;
}
function Menu({ title, name, options, value, onSelect }) {
  return (
    <label>
      {title}
      <select
        name={name}
        value={value}
        required
        onChange={(e) => onSelect(e.target.value)}
      >
        <option disabled value="">
          선택해 주세요
        </option>
        {options.map((x) => (
          <option key={x}>{x}</option>
        ))}
      </select>
    </label>
  );
}

export function RegisterTalent({
  u,
  go,
  save,
  run,
  busy,
  options,
  enter,
  logout,
  draft,
}) {
  const f = u?.freelance;
  const self = u?.memberType === "freelancer";
  const key = "talent:" + (u?.id ?? "guest");
  const [restored] = useState(() => draft || readDraft(key));
  const [step, move] = useState<number>(restored?.step || 0);
  const [info, set] = useState({
    activityName: self ? u.name : "",
    city: self ? u.city || "" : "",
    bio: self ? u.bio || "" : "",
    group: f?.group || "",
    duty: f?.duty || "",
    team: f?.team || "개인",
    affiliation: f?.affiliation || "",
    workplace: f?.workplace || "",
    schedule: f?.schedule || "",
    experience: f?.experience || "",
    available: f?.available || "",
    price: self ? String(u.services?.[0]?.price || "") : "",
    unit: self ? u.services?.[0]?.unit || "컷" : "컷",
    specialty: self ? u.services?.[0]?.specialty || "" : "",
    category: self ? u.category || "" : "",
    ...restored?.info,
  });
  const [saved, markSaved] = useState<boolean | null>(null);
  const initial = useRef(info);
  useEffect(() => {
    if ((u && !self) || (!restored && info === initial.current)) return;
    markSaved(writeDraft(key, { info, step }));
  }, [step, info, key, self, !!u]);
  const [photos, update] = useState<Shot[]>(() =>
    self && u.cover
      ? worksOf(u).map((x) => ({
          path: x.src,
          category: x.category,
          shot: x.cut,
        }))
      : [],
  );
  const [notice, warn] = useState("");
  const [progress, report] = useState("");
  const panel = useRef<HTMLFormElement>(null);
  const assign = (key: string, value: string) =>
    set((prev) => ({
      ...prev,
      [key]: value,
      ...(key === "group" ? { duty: "" } : {}),
    }));
  const field = (name: string) => ({
    name,
    value: info[name],
    onChange: (e) => assign(name, e.target.value),
  });
  const menu = (title: string, name: string, options: readonly string[]) => (
    <Menu
      {...{ title, name, options }}
      value={info[name]}
      onSelect={(v) => assign(name, v)}
    />
  );
  function next(n: number) {
    warn("");
    move(n);
    requestAnimationFrame(() =>
      panel.current?.scrollIntoView({ block: "start" }),
    );
  }
  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (u && !self) return;
    if (
      !info.activityName.trim() ||
      (info.team === "팀" && !info.affiliation.trim())
    )
      return warn("활동명과 팀 이름을 확인하세요.");
    if (step === 1 && (!Number(info.price) || Number(info.price) > 999999999))
      return warn("희망 단가를 1원 이상 999,999,999원 이하로 입력하세요.");
    if (step === 2 && (!info.city.trim() || !info.bio.trim()))
      return warn("활동 지역과 소개를 입력하세요.");
    if (!u && step === 2) return enter("signup", { info, step: 3 });
    if (step < 3) return next(step + 1);
    if (!photos.length)
      return warn("직접 작업한 사진을 한 장 이상 등록하세요.");
    if (!photos.some((p) => p.shot === info.specialty))
      return warn("대표 촬영 분야와 일치하는 사진이 한 장 이상 필요합니다.");
    const kinds = Array.from(
      new Set([info.category, ...photos.map((p) => p.category)]),
    );
    if (kinds.length > 8)
      return warn("사진 분류는 최대 8개까지 등록할 수 있어요.");
    const { activityName, city, bio, specialty, price, unit, ...professional } =
      info;
    const {
      group,
      duty,
      team,
      affiliation,
      workplace,
      schedule,
      experience,
      available,
    } = professional;
    const freelance = {
      group,
      duty,
      team,
      affiliation,
      workplace,
      schedule,
      experience,
      available,
    };
    run(async () => {
      try {
        await save(
          {
            activityName,
            city,
            bio,
            freelance,
            categories: kinds,
            services: [{ specialty, price, unit, maxCuts: options.maxCuts }],
          },
          photos,
          report,
        );
        clearDraft(key);
        clearDraft("talent:guest");
      } finally {
        report("");
      }
    });
  }
  function add(files: File[]) {
    if (files.length + photos.length > 100)
      return warn("사진은 최대 100장까지 등록할 수 있어요.");
    if (
      files.some(
        (x) =>
          !["image/jpeg", "image/png"].includes(x.type) ||
          x.size > PORTFOLIO_BYTES,
      )
    )
      return warn("장당 20MB 이하의 JPG 또는 PNG 사진을 선택하세요.");
    warn("");
    update([
      ...photos,
      ...files.map((file) => ({
        file,
        shot: cutIn(file.name.normalize("NFC"))[0] || info.specialty,
        category: info.category,
      })),
    ]);
  }
  const change = (i: number, key: string, v: string) =>
    update(photos.map((p, n) => (i === n ? { ...p, [key]: v } : p)));
  return (
    <section className="talentRegister">
      <div className="talentIntro">
        <span>FREELANCE</span>
        <h1>{self && u.cover ? "프리랜서 정보 관리" : "프리랜서 등록"}</h1>
        <p>촬영과 편집을 맡을 수 있는 분야와 조건을 브랜드에 알려 주세요.</p>
      </div>
      {step === 0 && <Benefits />}
      {u && !self ? (
        <div className="talentPanel">
          <h2>
            현재 {u.role === "brand" ? "브랜드" : "사업자 스튜디오"} 계정으로
            로그인했어요.
          </h2>
          <p>
            기존 프로젝트는 이 계정에 유지됩니다. 프리랜서로 활동하려면 별도
            계정으로 가입하세요.
          </p>
          <div className="talentActions">
            <button type="button" onClick={() => go(u.role)}>
              내 작업 공간
            </button>
            <button className="primary" onClick={logout}>
              로그아웃
            </button>
          </div>
        </div>
      ) : (
        <form className="talentPanel" ref={panel} onSubmit={submit}>
          {saved !== null && (
            <div className="draftNote" role="status">
              {saved
                ? "이 탭에 입력 내용이 저장돼요. 새로고침 후 새 사진은 다시 선택해 주세요."
                : "임시 저장할 수 없어요. 페이지를 닫지 마세요."}
            </div>
          )}
          <ol className="talentSteps">
            {steps.map((label, i) => (
              <li
                key={label}
                className={i <= step ? "done" : ""}
                aria-current={step === i ? "step" : undefined}
              >
                <b>{i < step ? <Check size={15} /> : i + 1}</b>
                <span>{label}</span>
              </li>
            ))}
          </ol>
          {!u && (
            <div className="talentGuest">
              <span>
                등록 전에도 작성해 볼 수 있어요. 사진을 올리려면 가입 후
                프리랜서를 선택하세요.
              </span>
              <button
                type="button"
                onClick={() => enter("signup", { info, step })}
              >
                회원가입
              </button>
              <button type="button" onClick={() => enter("login")}>
                로그인
              </button>
            </div>
          )}
          <div className="talentForm" key={step}>
            {step === 0 && (
              <>
                <h2>어떤 일을 하고 있나요?</h2>
                <label>
                  활동명
                  <input
                    {...field("activityName")}
                    required
                    maxLength={40}
                    placeholder="브랜드에 보일 이름"
                  />
                </label>
                <label>
                  소속 {info.team === "개인" ? "(선택)" : ""}
                  <input
                    {...field("affiliation")}
                    required={info.team === "팀"}
                    maxLength={40}
                    placeholder="팀 또는 회사 이름"
                  />
                </label>
                {menu("직군", "group", Object.keys(choices.jobs))}
                {menu("직무", "duty", choices.jobs[info.group] || [])}
                <fieldset>
                  <legend>프리랜서 유형</legend>
                  {["개인", "팀"].map((v) => (
                    <label key={v}>
                      <input
                        type="radio"
                        name="team"
                        value={v}
                        checked={info.team === v}
                        onChange={() => assign("team", v)}
                      />
                      {v}
                    </label>
                  ))}
                </fieldset>
              </>
            )}
            {step === 1 && (
              <>
                <h2>어떤 조건으로 일할 수 있나요?</h2>
                <p className="talentTip">
                  희망 단가는 프로필에 표시돼요. 공개프로젝트에 지원할 때는 작업
                  범위에 맞춰 총 견적을 따로 제안해요.
                </p>
                {menu("작업 방식", "workplace", choices.workplaces)}
                {menu("협업 형태", "schedule", choices.schedules)}
                <div>
                  <label htmlFor="talent-price">희망 단가 (원)</label>
                  <div className="talentPrice">
                    <select aria-label="금액 기준" {...field("unit")}>
                      {(options?.units || ["컷", "건", "시간"]).map((v) => (
                        <option key={v} value={v}>
                          {v}당
                        </option>
                      ))}
                    </select>
                    <input
                      id="talent-price"
                      {...field("price")}
                      required
                      pattern="[0-9]+"
                      inputMode="numeric"
                      maxLength={9}
                      placeholder="예) 50000"
                    />
                  </div>
                </div>
                <div>
                  <div className="talentDate">
                    <label htmlFor="available">작업 시작 가능일</label>
                    <button
                      type="button"
                      onClick={() => assign("available", today())}
                    >
                      오늘로 지정
                    </button>
                  </div>
                  <input
                    id="available"
                    {...field("available")}
                    type="date"
                    required
                  />
                </div>
              </>
            )}
            {step === 2 && (
              <>
                <h2>경력과 전문 분야를 알려 주세요</h2>
                {menu("관련 경력", "experience", choices.experience)}
                <label>
                  활동 지역
                  <input
                    {...field("city")}
                    maxLength={40}
                    required
                    placeholder="예) 서울 성동구"
                  />
                </label>
                {menu("대표 촬영 분류", "category", categories)}
                {menu("대표 컷 종류", "specialty", CUTS)}
                <label className="talentWide">
                  자기소개 · {info.bio.length}/300
                  <textarea
                    {...field("bio")}
                    required
                    rows={5}
                    maxLength={300}
                    placeholder="작업 스타일과 강점, 주요 경험을 적어 주세요."
                  />
                </label>
              </>
            )}
            {step === 3 && (
              <>
                <h2>대표 작업을 등록하세요</h2>
                <p className="talentTip">
                  {info.activityName} · {info.duty} · {info.specialty} ·{" "}
                  {info.unit}당 {won(Number(info.price))} / {info.workplace} ·{" "}
                  {info.schedule} · {info.available}부터
                </p>
                <label className="talentDrop">
                  <ImagePlus />
                  포트폴리오 추가　{photos.length}/100
                  <small>
                    첫 사진이 대표 이미지예요. JPG·PNG / 장당 20MB까지
                  </small>
                  <input
                    type="file"
                    multiple
                    accept="image/jpeg,image/png"
                    onChange={(e) => {
                      add(Array.from(e.target.files || []));
                      e.target.value = "";
                    }}
                  />
                </label>
                <div className="talentPhotos">
                  {photos.map((p, i) => (
                    <div key={i}>
                      <Preview image={p} />
                      <button
                        type="button"
                        aria-label={i + 1 + "번 사진 삭제"}
                        onClick={() => update(photos.filter((_, n) => i !== n))}
                      >
                        <X size={17} />
                      </button>
                      <select
                        aria-label={i + 1 + "번 사진 분류"}
                        value={p.category}
                        onChange={(e) => change(i, "category", e.target.value)}
                      >
                        {categories.map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                      </select>
                      <select
                        aria-label={i + 1 + "번 컷 종류"}
                        value={p.shot}
                        onChange={(e) => change(i, "shot", e.target.value)}
                      >
                        {CUTS.map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
                <p className="talentWide">
                  등록한 정보와 사진은 승인 후 공개돼요. 개인정보를 제외하고
                  공개 권한이 있는 작업만 등록하세요. 수정 시에도 심사 동안
                  공개와 신규 지원이 중지됩니다.
                </p>
              </>
            )}
          </div>
          {notice && (
            <p className="warn" role="alert">
              {notice}
            </p>
          )}
          <div className="talentActions">
            {step > 0 && (
              <button
                disabled={busy}
                type="button"
                onClick={() => next(step - 1)}
              >
                <ArrowLeft size={15} />
                이전 단계
              </button>
            )}
            <button disabled={busy} type="submit" className="primary">
              {progress ||
                (!u && step === 2
                  ? "가입 후 계속하기"
                  : step < 3
                    ? "다음 단계"
                    : options?.reviewEnabled
                      ? "심사 요청하기"
                      : "프로필 등록하기")}{" "}
              <ArrowRight size={16} />
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
