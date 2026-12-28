import { useState } from "react";
import { Lock } from "lucide-react";

const Sample = () => <em className="sampleMark">예시</em>;

/** 보내는 동안 단추를 막고, 실패하면 입력 내용을 남긴 채 이유를 보여 준다. */
function useSend(post, reload) {
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  async function send(path: string, body: object) {
    if (busy) return false;
    wait(true);
    fail("");
    try {
      await post(path, body);
      await reload();
      return true;
    } catch (e) {
      fail(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      wait(false);
    }
  }
  return { busy, error, send };
}

function Answer({ id, post, reload }) {
  const { busy, error, send } = useSend(post, reload);
  const [body, write] = useState("");
  return (
    <form
      className="talkForm"
      onSubmit={(e) => {
        e.preventDefault();
        send("answer", { id, body });
      }}
    >
      <textarea
        aria-label="답변 내용"
        required
        maxLength={1000}
        rows={3}
        placeholder="답변을 입력하세요."
        value={body}
        onChange={(e) => write(e.target.value)}
      />
      {error && (
        <p className="warn" role="alert">
          {error}
        </p>
      )}
      <button className="soft" disabled={busy}>
        답변 등록
      </button>
    </form>
  );
}

export default function Questions({ data, studio, u, login, post, reload }) {
  const { busy, error, send } = useSend(post, reload);
  const [body, write] = useState("");
  const [secret, hide] = useState(false);
  const owner = u?.id === studio.id;
  return (
    <>
      {u?.role === "brand" && (
        <form
          className="talkForm"
          onSubmit={async (e) => {
            e.preventDefault();
            if (
              await send("question", {
                studio: studio.id,
                body,
                private: secret,
              })
            )
              write("");
          }}
        >
          <textarea
            aria-label="문의 내용"
            required
            maxLength={500}
            rows={4}
            placeholder="촬영 방식, 일정, 비용 등 궁금한 점을 남겨 주세요."
            value={body}
            onChange={(e) => write(e.target.value)}
          />
          {error && (
            <p className="warn" role="alert">
              {error}
            </p>
          )}
          <div className="between">
            <label className="row">
              <input
                type="checkbox"
                checked={secret}
                onChange={(e) => hide(e.target.checked)}
              />
              비공개로 문의
            </label>
            <button className="primary" disabled={busy}>
              문의 등록
            </button>
          </div>
        </form>
      )}
      {!u && (
        <div className="talkForm between">
          <p>브랜드 계정으로 로그인하면 문의를 남길 수 있습니다.</p>
          <button className="soft" onClick={login}>
            로그인
          </button>
        </div>
      )}
      {data.questions.some((q) => q.sample) && (
        <p className="hint">‘예시’ 표시가 있는 문의는 화면 확인용입니다.</p>
      )}
      {data.questions.length ? (
        <ul className="talkList">
          {data.questions.map((q) => (
            <li key={q.id}>
              <div className="talkBy">
                <span className={"state " + (q.answered ? "done" : "")}>
                  {q.answered ? "답변 완료" : "답변 대기"}
                </span>
                <b>{q.brand}</b>
                {q.sample && <Sample />}
                <time>{q.created}</time>
              </div>
              <p>
                {q.private && <Lock size={14} aria-label="비공개" />}
                {q.body ?? "비공개 문의입니다."}
              </p>
              {q.answer && (
                <div className="reply">
                  <b>{studio.name}</b>
                  <p>{q.answer}</p>
                </div>
              )}
              {owner && !q.answered && (
                <Answer id={q.id} post={post} reload={reload} />
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="empty">아직 등록된 문의가 없습니다.</p>
      )}
    </>
  );
}
