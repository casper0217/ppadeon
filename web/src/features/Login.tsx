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
      {demo && (
        <form
          className="panel"
          onSubmit={form((b) => auth({ mode: "demo_viewer", id: Number(b.viewer), password: b.password }))}
        >
          <h3>시연 대화 열람 로그인</h3>
          <label>
            열람 계정
            <select name="viewer" defaultValue="" required>
              <option value="" disabled>계정 선택</option>
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <option key={n} value={100 + n}>열람자 {n}</option>
              ))}
            </select>
          </label>
          <Field
            name="password"
            type="password"
            label="열람용 비밀번호"
            autoComplete="current-password"
            minLength={12}
            maxLength={128}
          />
          <button className="soft">대화 열람 로그인</button>
        </form>
      )}
    </>
  );
}
