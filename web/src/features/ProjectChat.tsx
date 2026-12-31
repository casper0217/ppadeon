import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowDown, MessageCircle, Send, X } from "lucide-react";
import { api, ApiError } from "../api";
import "../styles/project-chat.css";

type Project = { id: number; title: string; brand: string; studio: string };
type Entry = {
  id: number;
  mine: boolean;
  text: string;
  image?: boolean;
  sentAt: number;
  seen: boolean;
};
type Page = { items: Entry[]; more: boolean };
const stamp = new Intl.DateTimeFormat("ko-KR", {
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function useProjectChat(
  account: number | undefined,
  jobs: Project[],
  brand: boolean,
  current: number,
) {
  const [opened, open] = useState(0);
  const [counts, setCounts] = useState<Record<number, number>>({});
  const project = jobs.find((j) => j.id === opened);
  const enabled = !!account && jobs.length > 0;
  useEffect(() => {
    open(0);
  }, [account, current]);
  useEffect(() => setCounts({}), [account]);
  useEffect(() => {
    if (!enabled || opened) return;
    let stopped = false,
      fetching = false;
    const update = async () => {
      if (fetching || document.hidden) return;
      fetching = true;
      try {
        const next = await api("messages/unread?account=" + account);
        if (!stopped) setCounts(next);
      } catch {
        // A failed count refresh should not interrupt a quote or upload.
      } finally {
        fetching = false;
      }
    };
    void update();
    const timer = window.setInterval(update, 8000);
    document.addEventListener("visibilitychange", update);
    return () => {
      stopped = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", update);
    };
  }, [account, enabled, opened]);
  const trigger = (job: Project) =>
    enabled && (
      <button
        type="button"
        className="projectChatOpen"
        aria-haspopup="dialog"
        aria-label={job.title + " 채팅 열기"}
        onClick={() => open(job.id)}
      >
        <MessageCircle size={17} /> 채팅
        {!!counts[job.id] && (
          <span aria-label="안 읽은 메시지">{counts[job.id]}</span>
        )}
      </button>
    );
  const dialog =
    account && project ? (
      <Conversation
        key={account + "-" + project.id}
        account={account}
        project={project}
        peer={brand ? project.studio : project.brand}
        close={() => open(0)}
      />
    ) : null;
  return { trigger, dialog };
}

function Conversation({
  account,
  project,
  peer,
  close,
}: {
  account: number;
  project: Project;
  peer: string;
  close: () => void;
}) {
  const base = "jobs/" + project.id + "/messages";
  const query = "?account=" + account;
  const dialog = useRef<HTMLDialogElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const lastId = useRef<number | undefined>(undefined);
  const prepend = useRef(0);
  const pending = useRef<{ text: string; requestId: string } | null>(null);
  const [draft, edit] = useState("");
  const [attachment, attach] = useState<File | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [sending, sendBusy] = useState(false);
  const [items, setItems] = useState<Entry[]>([]);
  const [ready, setReady] = useState(false);
  const [more, setMore] = useState(false);
  const [paging, pageBusy] = useState(false);
  const [away, setAway] = useState(false);
  const [error, problem] = useState("");
  const [syncError, syncProblem] = useState("");
  const [refresh, reload] = useState(0);

  useEffect(() => {
    const box = dialog.current!;
    box.showModal();
    return () => box.close();
  }, []);
  useEffect(() => {
    let stopped = false,
      loading = false;
    const load = async () => {
      if (stopped || document.hidden || loading) return;
      loading = true;
      try {
        const page: Page = await api(base + query);
        if (stopped) return;
        const start = page.items[0]?.id;
        if (!start || !lastId.current || lastId.current < start) {
          setItems(page.items);
          setMore(page.more);
        } else {
          setItems((old) => [
            ...old.filter((m) => m.id < start),
            ...page.items,
          ]);
        }
        setReady(true);
        syncProblem("");
        const last = page.items.at(-1);
        lastId.current = last?.id;
        if (
          last &&
          stick.current &&
          !document.hidden &&
          page.items.some((m) => !m.mine && !m.seen)
        ) {
          await api(base + "/read" + query, { through: last.id });
        }
      } catch (e) {
        if (stopped) return;
        if (e instanceof ApiError && [403, 404, 409].includes(e.status)) {
          setItems([]);
          stopped = true;
        }
        syncProblem(
          e instanceof ApiError
            ? e.message
            : "연결이 끊겼습니다. 다시 연결하는 중입니다.",
        );
      } finally {
        loading = false;
      }
    };
    void load();
    const timer = window.setInterval(load, 3000);
    document.addEventListener("visibilitychange", load);
    return () => {
      stopped = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
    };
  }, [base, query, refresh]);

  const bottom = () => {
    const el = thread.current!;
    el.scrollTop = el.scrollHeight;
    stick.current = true;
    setAway(false);
  };
  useLayoutEffect(() => {
    const el = thread.current!;
    if (prepend.current) {
      el.scrollTop += el.scrollHeight - prepend.current;
      prepend.current = 0;
    } else if (stick.current) bottom();
  }, [items]);
  const earlier = async () => {
    pageBusy(true);
    try {
      const page: Page = await api(base + query + "&before=" + items[0].id);
      if (!thread.current) return;
      problem("");
      prepend.current = thread.current!.scrollHeight;
      setItems((old) => [...page.items, ...old]);
      setMore(page.more);
    } catch {
      problem("이전 대화를 불러오지 못했습니다.");
    } finally {
      pageBusy(false);
    }
  };
  const send = async () => {
    const text = draft.trim();
    if ((!text && !attachment) || sending) return;
    if (attachment && text.length > 1900)
      return problem("사진 설명은 1,900자까지 입력하세요.");
    if (pending.current?.text !== text)
      pending.current = { text, requestId: crypto.randomUUID() };
    sendBusy(true);
    problem("");
    try {
      if (attachment) {
        const body = new FormData();
        body.append("requestId", pending.current.requestId);
        body.append("text", text);
        body.append("file", attachment);
        await api(base + "/image" + query, body);
        attach(null);
      } else await api(base + query, pending.current);
      pending.current = null;
      edit("");
      stick.current = true;
      reload((n) => n + 1);
    } catch (e) {
      problem(
        e instanceof ApiError
          ? e.message
          : "전송을 확인하지 못했습니다. 다시 보내세요.",
      );
    } finally {
      sendBusy(false);
    }
  };
  return (
    <dialog
      ref={dialog}
      className="projectChat"
      aria-label="프로젝트 채팅"
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close();
      }}
    >
      <div className="pcBody">
        <div className="pcHead">
          <MessageCircle size={22} />
          <div>
            <strong>{peer}</strong>
            <small>
              #{project.id} · {project.title}
            </small>
          </div>
          <button aria-label="채팅 닫기" onClick={close}>
            <X size={21} />
          </button>
        </div>
        <div
          className="pcThread"
          ref={thread}
          role="log"
          aria-label="메시지"
          onScroll={(e) => {
            const el = e.currentTarget;
            stick.current =
              el.scrollHeight - el.scrollTop - el.clientHeight < 42;
            setAway(!stick.current);
          }}
        >
          {more && !!items.length && (
            <button className="pcEarlier" disabled={paging} onClick={earlier}>
              이전 대화 보기
            </button>
          )}
          {!items.length && !syncError && (
            <div className="pcEmpty">
              <MessageCircle size={30} />
              <b>{ready ? "첫 메시지를 보내세요" : "대화 불러오는 중"}</b>이
              의뢰의 브랜드와 스튜디오만 참여합니다.
            </div>
          )}
          {items.map((m) => (
            <div key={m.id} className={m.mine ? "pcMsg mine" : "pcMsg"}>
              <div>
                {m.image && (
                  <a
                    target="_blank"
                    rel="noreferrer"
                    href={"/api/" + base + "/" + m.id + "/image" + query}
                  >
                    <img
                      alt="채팅 참고 사진 확대"
                      loading="lazy"
                      onLoad={() => {
                        if (stick.current && thread.current) bottom();
                      }}
                      src={"/api/" + base + "/" + m.id + "/image" + query}
                    />
                  </a>
                )}
                {m.text}
              </div>
              <small>
                {m.mine && (m.seen ? "읽음 · " : "안 읽음 · ")}
                {stamp.format(m.sentAt * 1000)}
              </small>
            </div>
          ))}
        </div>
        {away && (
          <button className="pcBottom" onClick={bottom}>
            <ArrowDown size={14} /> 최신 메시지
          </button>
        )}
        <form
          className="pcForm"
          onSubmit={(e) => {
            e.preventDefault();
            void send();
          }}
        >
          {(error || syncError) && <div role="alert">{error || syncError}</div>}
          <input
            ref={picker}
            type="file"
            accept="image/jpeg,image/png"
            hidden
            aria-label="참고 사진"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              if (
                !["image/jpeg", "image/png"].includes(file.type) ||
                !file.size ||
                file.size > 12_000_000
              )
                return problem("12MB 이하의 JPG·PNG 한 장을 선택하세요.");
              pending.current = null;
              problem("");
              attach(file);
            }}
          />
          {attachment && (
            <div className="pcAttachment">
              <small>{attachment.name} · 축소본 전송</small>
              <button
                type="button"
                disabled={sending}
                onClick={() => {
                  attach(null);
                  pending.current = null;
                }}
              >
                제거
              </button>
            </div>
          )}
          <textarea
            autoFocus
            aria-label="메시지 입력"
            placeholder="메시지를 입력하세요"
            rows={2}
            maxLength={attachment ? 1900 : 2000}
            value={draft}
            readOnly={sending}
            onChange={(e) => edit(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing &&
                e.keyCode !== 229
              ) {
                e.preventDefault();
                void send();
              }
            }}
          />
          <div>
            <button
              type="button"
              disabled={sending}
              onClick={() => picker.current?.click()}
            >
              사진 첨부
            </button>
            <small>
              {draft.length}/{attachment ? 1900 : 2000}
            </small>
            <button
              type="submit"
              disabled={(!draft.trim() && !attachment) || sending}
            >
              <Send size={15} /> 보내기
            </button>
          </div>
        </form>
      </div>
    </dialog>
  );
}
