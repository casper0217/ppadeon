import BrandLogo from "../components/BrandLogo";
import { useState } from "react";
import { Mail } from "lucide-react";
import { Field } from "../components/fields";
import { api } from "../api";
import { DemoButtons } from "./Login";
import { CompleteSignup, SocialButtons } from "./SocialLogin";

const memberTypes = [
  ["brand", "브랜드", "촬영을 의뢰하고 결과물을 검수해요."],
  ["freelancer", "프리랜서", "개인이나 팀으로 촬영과 편집을 맡아요."],
  ["business", "사업자 스튜디오", "스튜디오를 운영하고 촬영 상품을 판매해요."],
];
export function MemberSetup({ u, initial, submit, busy, error, logout }) {
  const [kind, pick] = useState(initial || "");
  const [include, toggle] = useState(false);
  const business = kind === "business" || (kind === "brand" && include);
  const [info, update] = useState({
    name: "",
    registration: "",
    industry: "",
    size: "",
    overseas: false,
    referrer: "",
  });
  const bind = (k) => ({
    name: k,
    value: info[k],
    onChange: (e) => update({ ...info, [k]: e.target.value }),
  });
  const ok =
    info.name.trim() &&
    info.industry &&
    info.size &&
    (info.overseas || /^[0-9]{10}$/.test(info.registration));

  return (
    <main className="memberSetup">
      <div className="talentTop">
        <b>
          <BrandLogo />
        </b>
        <button onClick={logout}>로그아웃</button>
      </div>
      <div className="memberInner">
        <h1>회원 정보 등록</h1>
        <p>{u.name}님, 빠던에서 어떻게 활동할까요?</p>
        <div className="memberTypes" role="group" aria-label="활동 유형">
          {memberTypes.map(([key, title, desc]) => (
            <button
              key={key}
              type="button"
              aria-pressed={key === kind}
              onClick={() => pick(key)}
            >
              <span />
              <b>{title}</b>
              <small>{desc}</small>
            </button>
          ))}
        </div>
        {kind === "brand" && (
          <label className="includeBiz">
            <input
              type="checkbox"
              checked={include}
              onChange={(e) => toggle(e.target.checked)}
            />{" "}
            사업자 정보 함께 등록 (선택)
          </label>
        )}
        {kind === "freelancer" && (
          <p>
            사업자등록번호 없이 시작할 수 있어요. 다음 화면에서 활동명, 직무,
            작업 조건과 포트폴리오를 등록하세요.
          </p>
        )}
        <form
          className="companyForm"
          onSubmit={(e) => {
            e.preventDefault();
            if (kind && (!business || ok))
              submit({ kind, ...(business ? { company: info } : {}) });
          }}
        >
          {business && (
            <div className="memberBusiness">
              <label>
                기업명
                <input
                  {...bind("name")}
                  required
                  maxLength={40}
                  placeholder="기업명을 입력해주세요."
                />
              </label>
              <div>
                <div className="corpNumber">
                  <label htmlFor="registration">사업자 등록번호</label>
                  <label>
                    <input
                      type="checkbox"
                      name="overseas"
                      checked={info.overseas}
                      onChange={(e) =>
                        update({
                          ...info,
                          overseas: e.target.checked,
                          registration: "",
                        })
                      }
                    />{" "}
                    해외 기업
                  </label>
                </div>
                <input
                  id="registration"
                  name="registration"
                  inputMode="numeric"
                  required={!info.overseas}
                  disabled={info.overseas}
                  value={info.registration}
                  onChange={(e) =>
                    update({
                      ...info,
                      registration: e.target.value
                        .replace(/[^0-9]/g, "")
                        .slice(0, 10),
                    })
                  }
                  placeholder={
                    info.overseas
                      ? "해외 기업은 입력하지 않아도 됩니다."
                      : "- 제외 10자리"
                  }
                />
                <small>
                  등록번호는 입력 형식만 확인합니다. 사업자 인증은 별도입니다.
                </small>
              </div>
              {(
                [
                  [
                    "industry",
                    "산업 선택",
                    "산업",
                    [
                      "패션·의류",
                      "뷰티·화장품",
                      "식품·음료",
                      "리빙·인테리어",
                      "주얼리·잡화",
                      "디지털·가전",
                      "사진·영상 스튜디오",
                      "광고·마케팅",
                      "기타",
                    ],
                  ],
                  [
                    "size",
                    "기업의 직원 수",
                    "직원 수",
                    [
                      "1인",
                      "2~9명",
                      "10~49명",
                      "50~99명",
                      "100~299명",
                      "300명 이상",
                    ],
                  ],
                ] as const
              ).map(([k, title, n, options]) => (
                <label key={k}>
                  {title}
                  <select {...bind(k)} required>
                    <option disabled value="">
                      {n}을 선택해주세요
                    </option>
                    {options.map((o) => (
                      <option key={o}>{o}</option>
                    ))}
                  </select>
                </label>
              ))}
              <label>
                추천인
                <input
                  {...bind("referrer")}
                  maxLength={60}
                  placeholder="추천인이 있을 경우 입력해 주세요"
                />
              </label>

              <small>사업자 정보는 공개 프로필에 표시되지 않습니다.</small>
            </div>
          )}
          {error && (
            <p className="warn" role="alert">
              {error}
            </p>
          )}
          <small>
            등록 후 활동 유형은 고정됩니다. 의뢰와 지원에 사용할 유형을 확인해
            주세요.
          </small>
          <button
            className="primary"
            disabled={!kind || busy || (business && !ok)}
          >
            {kind === "freelancer" ? "프리랜서 정보 입력" : "회원 정보 저장"}
          </button>
        </form>
      </div>
    </main>
  );
}

function Credentials({ join, busy }) {
  return (
    <>
      {join && <Field label="이름 또는 닉네임" name="name" maxLength={40} />}
      <Field
        label="이메일"
        name="email"
        type="email"
        placeholder="name@example.com"
        autoComplete="email"
        maxLength={200}
      />
      <Field
        label="비밀번호"
        name="password"
        type="password"
        placeholder={join ? "12자 이상" : "비밀번호 입력"}
        minLength={join ? 12 : 8}
        maxLength={128}
        autoComplete={join ? "new-password" : "current-password"}
      />
      {join && (
        <>
          <Field
            label="비밀번호 확인"
            type="password"
            name="passwordAgain"
            minLength={12}
            maxLength={128}
            autoComplete="new-password"
          />
          <label>
            <input type="checkbox" required name="agree" /> 계정과 활동 기록
            저장에 동의합니다.
          </label>
        </>
      )}
      <button disabled={busy} className="continue">
        {join ? "가입하고 시작하기" : "로그인"}
      </button>
    </>
  );
}

function Recovery({ back }) {
  const [email, setEmail] = useState("");
  const [stage, setStage] = useState("request");
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  const reset = stage === "reset";
  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    const fields = new FormData(e.currentTarget);
    const password = fields.get("password");
    if (reset && password !== fields.get("again"))
      return warn("비밀번호가 일치하지 않습니다.");
    wait(true);
    warn("");
    try {
      await api(
        "password/" + stage,
        reset
          ? { email, code: String(fields.get("code")).trim(), password }
          : { email },
      );
      setStage(reset ? "done" : "reset");
    } catch (e) {
      warn(e instanceof Error ? e.message : "요청을 확인하지 못했어요.");
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <h1>비밀번호 재설정</h1>
      {stage === "done" ? (
        <p>기존 로그인을 종료했어요. 새 비밀번호로 로그인하세요.</p>
      ) : (
        <form onSubmit={submit}>
          <p>
            {reset
              ? "이메일 가입 계정이면 코드를 보냈어요. 10분 안에 최신 코드를 붙여 넣으세요."
              : "가입한 이메일 주소를 입력하세요. 소셜 계정은 해당 로그인 서비스를 이용하세요."}
          </p>
          <label>
            이메일
            <input
              type="email"
              required
              value={email}
              maxLength={200}
              autoComplete="email"
              onChange={(e) => setEmail(e.target.value.trim())}
              readOnly={reset}
            />
          </label>
          {reset && (
            <>
              <Field
                label="이메일 인증 코드"
                name="code"
                autoComplete="one-time-code"
                maxLength={64}
              />
              <Field
                label="새 비밀번호"
                name="password"
                type="password"
                minLength={12}
                maxLength={128}
                placeholder="12자 이상"
                autoComplete="new-password"
              />
              <Field
                label="새 비밀번호 확인"
                name="again"
                type="password"
                minLength={12}
                maxLength={128}
                autoComplete="new-password"
              />
            </>
          )}
          {error && (
            <p className="accessError" role="alert">
              {error}
            </p>
          )}
          <button className="continue" disabled={busy}>
            {reset ? "비밀번호 변경" : "인증 코드 요청"}
          </button>
          {reset && (
            <button
              className="backLink"
              type="button"
              disabled={busy}
              onClick={() => {
                setStage("request");
                warn("");
              }}
            >
              다시 요청하기
            </button>
          )}
        </form>
      )}
      <button className="backLink" disabled={busy} onClick={back}>
        로그인으로 돌아가기
      </button>
    </>
  );
}

export default function Access({
  page,
  go,
  role,
  as,
  auth,
  busy,
  error,
  form,
  demo,
  labels,
  localQA,
}) {
  const social =
    page === "signup" && new URLSearchParams(location.search).has("role");
  const join = page === "signup" || page === "company";
  const [warning, warn] = useState("");
  const [recover, toggle] = useState(false);
  const submit = (e) => {
    e.preventDefault();
    const { passwordAgain, ...values } = Object.fromEntries(
      new FormData(e.currentTarget),
    );
    if (join && values.password !== passwordAgain)
      return warn("비밀번호가 일치하지 않습니다.");
    warn("");
    auth({
      ...values,
      mode: join ? "join" : "login",
      ...(join ? { role: "member", agree: values.agree === "on" } : {}),
    });
  };
  return (
    <div className="access">
      <header>
        <button onClick={() => go("")}>
          <BrandLogo /> 통합 로그인
        </button>
      </header>
      <div className={"accessBody " + (page === "login" ? "chooser" : "")}>
        <div className="accessCard">
          {recover ? (
            <Recovery back={() => toggle(false)} />
          ) : social ? (
            <CompleteSignup {...{ go, form }} />
          ) : page === "login" ? (
            <>
              <h1>제품 촬영의 모든 과정, 빠던</h1>
              <p>
                스튜디오 선택부터 촬영 의뢰와 검수까지
                <br />
                하나의 계정으로 시작하세요.
              </p>
              <SocialButtons role={role} />
              <button className="emailStart" onClick={() => go("email")}>
                <Mail size={18} />
                이메일로 시작하기
              </button>
              <button className="continue qaStart" onClick={() => go("signup")}>
                회원가입
              </button>
              <div className="accessLinks">
                <button onClick={() => go("email")}>기존 계정 로그인</button>
                <button onClick={() => go("freelance")}>프리랜서 안내</button>
              </div>
              <DemoButtons {...{ demo, labels, auth }} />
            </>
          ) : (
            <>
              <h1>{join ? "회원가입" : "이메일 로그인"}</h1>
              {join && (
                <p>
                  가입 후 회원 정보에서 브랜드, 프리랜서, 사업자 스튜디오를
                  선택해요.
                </p>
              )}
              <form onSubmit={submit}>
                <Credentials join={join} busy={busy} />
              </form>
              <div className="accessLinks">
                {!join && (
                  <button onClick={() => toggle(true)}>비밀번호 찾기</button>
                )}
                <button onClick={() => go(join ? "email" : "signup")}>
                  {join ? "기존 계정 로그인" : "처음이라면 회원가입"}
                </button>
              </div>
              <button className="backLink" onClick={() => go("login")}>
                다른 방법으로 로그인
              </button>
            </>
          )}
          {!recover && (warning || error) && (
            <p className="accessError" role="alert">
              {warning || error}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
