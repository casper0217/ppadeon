import { Field } from "../components/fields";
export function DemoButtons({ demo, labels, auth }) {
  return (
    demo && (
      <div className="demo">
        <small>로컬 시연 계정으로 체험하기</small>
        <div className="actions">
          {Object.entries(labels as Record<string, string>).filter(([r]) => ["brand", "studio", "admin"].includes(r)).map(([r, v]) => (
            <button
              key={r}
              type="button"
              onClick={() =>
                auth({
                  mode: "demo",
                  id: { brand: 9, studio: 1, admin: 10 }[r],
                })
              }
            >
              {v}
            </button>
          ))}
        </div>
      </div>
    )
  );
}
export function AdminLogin({ form, auth, labels, demo }) {
  return (
    <>
      <h2>관리자 로그인</h2>
      <form onSubmit={form((b) => auth({ ...b, mode: "admin" }))}>
        <Field
          name="email"
          type="email"
          label="이메일"
          placeholder="name@example.com"
        />
        <Field
          name="password"
          label="비밀번호"
          type="password"
          autoComplete="current-password"
          minLength={8}
          maxLength={128}
        />
        <button className="primary">로그인</button>
      </form>
      <DemoButtons {...{ demo, labels, auth }} />
      {demo && <div className="demo"><p>대화 열람 시연 계정 (이 PC에서만 사용)</p>
        {[1, 2, 3, 4, 5, 6].map(n => <button key={n} type="button" onClick={() => auth({mode:"demo", id:100+n})}>열람자 {n}</button>)}
      </div>}
    </>
  );
}
