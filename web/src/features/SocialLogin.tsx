import { useEffect, useState } from "react";
import { api } from "../api";
export function SocialButtons({ role }) {
  const [ready, set] = useState<Record<string, boolean> | null>(null);
  const [notice, message] = useState("");
  useEffect(() => {
    api("social/providers")
      .then(set)
      .catch(() => message("로그인 설정을 불러오지 못했습니다."));
  }, []);
  const status = new URLSearchParams(location.search).get("social");
  const errors = {
    origin: "등록된 서비스 주소로 접속하세요.",
    google_lan: "Google 로그인은 내부망 IP에서 사용할 수 없습니다. 서버 PC에서 http://127.0.0.1:8715/login 을 열거나 다른 로그인 방법을 선택하세요.",
  };
  return (
    <div className="social">
      {Object.entries({
        kakao: "카카오",
        naver: "네이버",
        google: "Google",
      }).map(([k, v]) => (
        <button
          type="button"
          className={k}
          key={k}
          disabled={ready === null}
          onClick={() =>
            ready?.[k]
              ? location.assign("/api/social/" + k + "/start?role=" + role)
              : message(
                  v +
                    " 로그인은 앱 키 등록 후 사용할 수 있습니다. 이메일로 계속하세요.",
                )
          }
        >
          <b aria-hidden="true">
            {k === "google" ? (
              "G"
            ) : k === "naver" ? (
              "N"
            ) : (
              <svg
                width="18"
                height="18"
                viewBox="0 0 20 20"
                fill="currentColor"
              >
                <path d="M10 2C5 2 1 5 1 9c0 2.6 1.9 4.8 4.6 6l-1 3.5L9 16h1c5 0 9-3 9-7s-4-7-9-7Z" />
              </svg>
            )}
          </b>
          {v} 계정으로 계속하기
        </button>
      ))}
      {(notice || status) && (
        <p role="status">
          {notice || (status === "origin" || status === "google_lan"
            ? errors[status]
            : "인증이 완료되지 않았습니다. 다시 시도하세요.")}
        </p>
      )}
    </div>
  );
}

export function CompleteSignup({ form, go }) {
  const [role, change] = useState(
    new URLSearchParams(location.search).get("role") === "studio"
      ? "studio"
      : "brand",
  );
  return (
    <section className="panel narrow">
      <h2>간편 가입 마무리</h2>
      <p>촬영을 의뢰할 브랜드 또는 작업을 맡을 스튜디오를 선택하세요.</p>
      <form
        onSubmit={form(async (b) => {
          await api("social/complete", {
            role,
            name: b.name,
            agree: b.agree === "on",
          });
          go(role === "studio" ? "profile" : role);
        })}
      >
        <label>
          회원 유형
          <select value={role} onChange={(e) => change(e.target.value)}>
            <option value="brand">브랜드</option>
            <option value="studio">스튜디오</option>
          </select>
        </label>
        <label>
          {role === "studio" ? "입점 활동명 (사업자명 제외)" : "표시 이름"}
          <input required name="name" maxLength={40} />
        </label>
        <label>
          <input type="checkbox" name="agree" required /> 소셜 계정 식별자 및
          활동 기록 저장에 동의합니다.
        </label>
        <button className="primary">가입 완료</button>
      </form>
    </section>
  );
}
