import { useState } from "react";
import { Aperture, Mail } from "lucide-react";
import { Field } from "../components/fields";
import { DemoButtons } from "./Login";
import { CompleteSignup, SocialButtons } from "./SocialLogin";

function Company({ go, role, as, submit, busy }) {
  const [next, set] = useState(false);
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
  if (next)
    return (
      <>
        <h1>기업 계정 만들기</h1>
        <form key="account" onSubmit={submit(info)}>
          <p>{info.name}</p>
          <div className="typeSelect">
            {["brand", "studio"].map((r, i) => (
              <button
                type="button"
                key={r}
                aria-pressed={role === r}
                onClick={() => as(r)}
              >
                {i ? "스튜디오 · 촬영 제공" : "브랜드 · 촬영 의뢰"}
              </button>
            ))}
          </div>
          {role === "studio" && (
            <small>
              가입 후 입점 등록 화면에서 활동명, 전문 분야, 소개글, 서비스
              가격과 포트폴리오를 등록하세요. 기업명은 자동으로 공개되지
              않습니다.
            </small>
          )}
          <Credentials join company busy={busy} />
          <button type="button" onClick={() => set(false)}>
            기업 정보 수정
          </button>
        </form>
      </>
    );
  return (
    <>
      <h1>기업 회원가입</h1>
      <form
        key="company"
        className="companyForm"
        onSubmit={(e) => {
          e.preventDefault();
          if (ok) {
            set(true);
            window.scrollTo(0, 0);
          }
        }}
      >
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
              ["1인", "2~9명", "10~49명", "50~99명", "100~299명", "300명 이상"],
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
        <div className="companyButtons">
          <button type="button" onClick={() => go("business")}>
            취소
          </button>
          <button disabled={!ok}>계속하기</button>
        </div>
      </form>
    </>
  );
}

function Credentials({ join, company = false, busy }) {
  return (
    <>
      {join && !company && (
        <Field label="브랜드 이름" name="name" maxLength={40} />
      )}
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
            <input type="checkbox" required name="agree" />{" "}
            {company ? "기업 정보, " : ""}계정과 활동 기록 저장에 동의합니다.
          </label>
        </>
      )}
      <button disabled={busy} className="continue">
        {join ? "가입하고 시작하기" : "로그인"}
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
}) {
  const [join, set] = useState(false),
    [warning, warn] = useState("");
  const company = page === "company";
  const submit = (info) => (e) => {
    e.preventDefault();
    const { passwordAgain, ...values } = Object.fromEntries(
      new FormData(e.currentTarget),
    );
    const signing = company || join;
    if (signing && values.password !== passwordAgain) {
      warn("비밀번호가 일치하지 않습니다.");
      return;
    }
    warn("");
    auth({
      ...values,
      mode: signing ? "join" : "login",
      role: company ? role : "brand",
      ...(company ? { name: info.name, company: info } : {}),
    });
  };
  return (
    <div className="access">
      <header>
        <button onClick={() => go("")}>
          <Aperture />
          빠던 통합 로그인
        </button>
      </header>
      <div className={"accessBody " + (page === "login" ? "chooser" : "")}>
        <div className="accessCard">
          {page === "signup" ? (
            <CompleteSignup {...{ go, form }} />
          ) : company ? (
            <Company {...{ go, role, as, submit, busy }} />
          ) : page === "login" ? (
            <>
              <h1>제품 촬영의 모든 과정, 빠던</h1>
              <p>
                스튜디오 찾기부터 촬영 의뢰와 검수까지
                <br />
                하나의 계정으로 시작하세요.
              </p>
              <SocialButtons role={role} />
              <button className="emailStart" onClick={() => go("email")}>
                <Mail size={18} />
                이메일로 시작하기
              </button>
              <div className="accessLinks">
                <button onClick={() => go("email")}>기존 계정 로그인</button>
                <button onClick={() => go("company")}>기업 회원가입</button>
              </div>
              <DemoButtons {...{ demo, labels, auth }} />
            </>
          ) : (
            <>
              <h1>{join ? "브랜드 회원가입" : "이메일 로그인"}</h1>
              <form key={String(join)} onSubmit={submit(null)}>
                <Credentials join={join} busy={busy} />
              </form>
              <div className="accessLinks">
                <button
                  onClick={() => {
                    set(!join);
                    warn("");
                  }}
                >
                  {join ? "기존 계정 로그인" : "처음이라면 회원가입"}
                </button>
                <button onClick={() => go("company")}>기업 회원가입</button>
              </div>
              <button className="backLink" onClick={() => go("login")}>
                다른 방법으로 로그인
              </button>
            </>
          )}
          {(warning || error) && (
            <p className="accessError" role="alert">
              {warning || error}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
