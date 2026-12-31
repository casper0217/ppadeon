import { testCopy } from "../components/fields";
import { useEffect, useRef, useState } from "react";
import { Headset, History, Send, X } from "lucide-react";
import camiLauncher from "./cami-hover.gif";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, ApiError } from "../api";
import fashionGroups from "../components/FashionGroups";
import { photo } from "../components/fields";
import ChatbotVoiceInput from "./ChatbotVoiceInput";
import "../styles/chatbot.css";

type ChatAction = {
  label: string;
  page?: string;
  jobId?: number;
  projectAction?: string;
  studioId?: number;
  /** 의뢰할 수 없는 테스트 스튜디오라 포트폴리오만 연다. */
  view?: boolean;
  /** 질문과 맞는, 스튜디오가 적은 해시태그 */
  tags?: string[];
  cut?: string;
  url?: string;
  support?: boolean;
  category?: string;
};
type Reference = { title: string; image: string; thumbnail?: string; link: string; source?: "google" };
type Message = {
  role: "user" | "assistant";
  content: string;
  actions?: ChatAction[];
  references?: Reference[];
  referenceSearch?: string;
  turnId?: number;
};

const CATEGORY_QUESTIONS = {
  reference: "촬영 레퍼런스 찾아줘",
  studio: "촬영 스튜디오 추천해줘",
};
const QUICK_QUESTIONS = [
  { action: "reference", label: "촬영 레퍼런스", question: CATEGORY_QUESTIONS.reference },
  { action: "studio", label: "스튜디오 추천", question: CATEGORY_QUESTIONS.studio },
  { action: "project", label: "내 프로젝트", question: "지금 내가 처리해야 할 일이 뭐야?" },
  { action: "support", label: "고객센터", question: "운영사 고객센터에 문의하고 싶어" },
] as const;
type QuickAction = typeof QUICK_QUESTIONS[number]["action"];
type QuestionRetry = { message: string; id: string };
type SavedAnswerError = { message: string };

const GREETING: Message = {
  role: "assistant",
  content:
    "안녕하세요. 빠던 업무 도우미예요. 컷 무드 레퍼런스 찾기, 스튜디오 추천과 견적 문의 연결, 프로젝트 상태 확인, 운영사 고객센터 문의를 도와드릴게요.",
};

const HISTORY_SIGN_IN_MESSAGE = "브랜드 계정으로 로그인해 주세요.";
const MAX_QUESTION_LENGTH = 2000;

function historyAccessDenied(error: unknown) {
  return error instanceof ApiError && (error.status === 401 || error.status === 403);
}

/** 카드에 보일 사진의 순서. 컷 종류를 물었으면 그 컷으로 확인된 사진을 고른다. */
const shownWork = (studio: any, cut?: string) =>
  cut ? worksOf(studio).findIndex((work) => work.cut === cut) : 0;

export default function BrandChatbot({
  brandId,
  go,
  studios,
  request,
  openStudio,
  initiallyOpen = false,
}: {
  brandId: number;
  go: (page: string, id?: number, category?: string) => void;
  studios: any[];
  request: (studio?: any) => void;
  openStudio: (studio: any, start?: number, tab?: string) => void;
  initiallyOpen?: boolean;
}) {
  const [open, setOpen] = useState(initiallyOpen);
  const [categoryAction, setCategoryAction] = useState<"reference" | "studio" | null>(null);
  const pendingKey = `ppadeon:chat:pending:${brandId}`;
  const [pendingRequests, setPendingRequests] = useState<string[]>([]);
  const [allowNewQuestion, setAllowNewQuestion] = useState(false);
  const pendingRecovery = pendingRequests.length > 0;
  // Once the last retry resolves, a later request in another tab needs its own notice.
  useEffect(() => {
    if (!pendingRecovery) setAllowNewQuestion(false);
  }, [pendingRecovery]);
  const [supportOpen, setSupportOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([GREETING]);
  const [input, setInput] = useState("");
  const [supportEmail, setSupportEmail] = useState("");
  const [supportMessage, setSupportMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | SavedAnswerError>("");
  const [notice, setNotice] = useState("");
  const [historyView, setHistoryView] = useState(false);
  const [historyMessages, setHistoryMessages] = useState<Message[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyFailed, setHistoryFailed] = useState(false);
  const [historyUnavailable, setHistoryUnavailable] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const retryQuestions = useRef<Partial<Record<QuickAction | "free", QuestionRetry>>>({});
  const supportRetryRef = useRef<{ message: string; email: string; id: string } | null>(null);
  const sendingRef = useRef(false);

  useEffect(() => {
    if (!open) return;
    let expiryTimer: number | undefined;
    function readPending() {
      window.clearTimeout(expiryTimer);
      try {
        const keys = Object.keys(localStorage).filter(key =>
          key === pendingKey || key.startsWith(`${pendingKey}:`),
        );
        const ids = new Set<string>();
        let nextExpiry = Infinity;
        for (const key of keys) {
          const [timestamp, requestId] = (localStorage.getItem(key) ?? "").split(":");
          const age = Date.now() - Number(timestamp);
          if (requestId && age >= 0 && age < 15 * 60_000) {
            ids.add(requestId);
            nextExpiry = Math.min(nextExpiry, 15 * 60_000 - age);
          } else localStorage.removeItem(key);
        }
        setPendingRequests([...ids]);
        if (ids.size) expiryTimer = window.setTimeout(readPending, nextExpiry);
      } catch {
        setPendingRequests([]);
      }
    }
    function syncPending(event: StorageEvent) {
      if (event.key === null || event.key === pendingKey || event.key.startsWith(`${pendingKey}:`)) readPending();
    }
    readPending();
    window.addEventListener("storage", syncPending);
    return () => {
      window.clearTimeout(expiryTimer);
      window.removeEventListener("storage", syncPending);
    };
  }, [open, pendingKey]);

  function clearPending(requestId: string) {
    if (!requestId) return;
    try {
      localStorage.removeItem(`${pendingKey}:${requestId}`);
      if (localStorage.getItem(pendingKey)?.split(":")[1] === requestId) localStorage.removeItem(pendingKey);
    } catch {
      // Storage can be unavailable in restricted browser sessions.
    }
    setPendingRequests(current => current.filter(id => id !== requestId));
  }

  async function loadHistory() {
    setHistoryLoading(true);
    setHistoryMessages([]);
    setHistoryFailed(false);
    setHistoryUnavailable(false);
    try {
      const data = await api("chatbot/history");
      if (!data.enabled) { setHistoryUnavailable(true); return; }
      const restored: Message[] = [];
      for (const turn of data.turns || []) {
        restored.push({ role: "user", content: turn.question, turnId: turn.id });
        const response = turn.response;
        restored.push({
          role: "assistant",
          content: response.answer,
          turnId: turn.id,
          actions: Array.isArray(response.actions)
            ? response.actions.filter((action: ChatAction) => !action.projectAction)
            : [],
          references: response.references,
          referenceSearch: response.actions?.find((action: ChatAction) =>
            !action.category && action.url?.startsWith("https://kr.pinterest.com/search/pins/")
          )?.url,
        });
      }
      setHistoryMessages(restored);
      const savedIds = new Set((data.turns || []).map(turn => turn.requestId));
      for (const requestId of pendingRequests) {
        if (savedIds.has(requestId)) clearPending(requestId);
      }
    } catch (failure) {
      if (historyAccessDenied(failure)) setError(HISTORY_SIGN_IN_MESSAGE);
      else setHistoryFailed(true);
    } finally {
      setHistoryLoading(false);
    }
  }

  function showHistory(show: boolean) {
    setError("");
    setNotice("");
    setSupportOpen(false);
    setHistoryView(show);
    if (show) void loadHistory();
  }

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [messages, historyMessages, historyView, busy, open, supportOpen]);

  async function send(text: string, quickAction?: QuickAction, category?: string) {
    const message = text.trim();
    if (!message || busy || sendingRef.current) return;
    const retryKey = quickAction ?? "free";
    const previous = retryQuestions.current[retryKey];
    const retryId = previous?.message === message ? previous.id : undefined;
    const requestId = retryId ?? crypto.randomUUID();
    const pendingEntry = quickAction ? "" : requestId;
    if (pendingEntry) {
      setAllowNewQuestion(pendingRecovery);
      try {
        localStorage.setItem(`${pendingKey}:${requestId}`, `${Date.now()}:${requestId}`);
      } catch {
        // The question can still be sent if storage is unavailable.
      }
    }
    sendingRef.current = true;
    retryQuestions.current[retryKey] = { message, id: requestId };
    const history = messages
      .slice(-10)
      .map(({ role, content }) => ({ role, content: content.slice(0, 2000) }));
    setMessages((prev) => [...prev, { role: "user", content: message }]);
    setError("");
    setNotice("");
    setBusy(true);
    let answerSaved = false;
    try {
      const result = await api("chatbot", { message, history, requestId, quickAction, category });
      if (Number.isInteger(result.turnId)) {
        answerSaved = true;
        await api(`chatbot/history/${result.turnId}/status`);
      }
      delete retryQuestions.current[retryKey];
      clearPending(pendingEntry);
      if (!quickAction) setInput((draft) => draft === text ? "" : draft);
      setMessages((prev) => [
        ...prev.slice(0, -1).map((entry) => quickAction === "project"
          ? { ...entry, actions: entry.actions?.filter((action) => !action.projectAction) }
          : entry),
        { ...prev[prev.length - 1], turnId: result.turnId },
        {
          role: "assistant",
          content: result.answer,
          turnId: result.turnId,
          actions: Array.isArray(result.actions) ? result.actions : [],
          references: Array.isArray(result.references) ? result.references : [],
          referenceSearch: result.actions?.find((action: ChatAction) =>
            !action.category && action.url?.startsWith("https://kr.pinterest.com/search/pins/")
          )?.url,
        },
      ]);
    } catch (failure) {
      setMessages((prev) => prev.slice(0, -1));
      const temporaryFailure = failure instanceof TypeError || (failure instanceof ApiError && failure.status >= 500);
      if (!temporaryFailure) clearPending(pendingEntry);
      if (failure instanceof ApiError && failure.status === 410) {
        delete retryQuestions.current[retryKey];
        if (!quickAction) setInput((draft) => draft === text ? "" : draft);
        setNotice(failure.message);
      } else if (answerSaved && temporaryFailure) {
        setError({ message: "답변은 저장됐어요. 대화 내역에서 확인할 수 있어요." });
      } else if (!quickAction && temporaryFailure) {
        const explanation = failure instanceof ApiError && failure.status === 504
          ? "답변 시간이 초과됐어요."
          : "답변을 가져오지 못했어요.";
        setError(explanation + " 질문을 다시 보내거나 내 프로젝트와 고객센터를 이용할 수 있어요.");
      } else {
        setError(failure instanceof Error ? failure.message : "답변을 가져오지 못했습니다.");
      }
    } finally {
      sendingRef.current = false;
      setBusy(false);
    }
  }

  async function deleteTurn(id: number) {
    if (busy || deletingId !== null) return;
    if (!window.confirm("이 질문과 답변을 삭제하시겠어요?")) return;
    setDeletingId(id);
    setError("");
    setNotice("");
    try {
      await api("chatbot/history/delete", { id });
      setMessages((previous) => previous.filter((message) => message.turnId !== id));
      setHistoryMessages((previous) => previous.filter((message) => message.turnId !== id));
      setNotice("선택한 질문과 답변을 삭제했습니다.");
    } catch (e) {
      if (historyAccessDenied(e)) {
        setHistoryMessages([]);
        setError(HISTORY_SIGN_IN_MESSAGE);
      } else if (e instanceof TypeError || (e instanceof ApiError && e.status >= 500)) {
        setError("삭제 결과를 확인하지 못했어요. 같은 대화를 다시 삭제해 주세요.");
      } else {
        setError(e instanceof Error ? e.message : "대화를 삭제하지 못했습니다.");
      }
    } finally {
      setDeletingId(null);
    }
  }

  async function runAction(action: ChatAction, message: Message) {
    if (busy || sendingRef.current || deletingId !== null) return;
    if (action.projectAction && action.jobId) {
      const replaceCard = (content: string, actions: ChatAction[]) =>
        setMessages((previous) => previous.map((entry) =>
          entry === message ? { ...entry, content, actions } : entry,
        ));
      sendingRef.current = true;
      setBusy(true);
      setError("");
      setNotice("");
      try {
        const current = await api(`chatbot/projects/${action.jobId}/action`);
        const next = current.actions[0];
        if (next?.projectAction !== action.projectAction) {
          replaceCard(current.answer, current.actions);
          setNotice("프로젝트 상태가 바뀌었어요. 최신 안내를 확인해 주세요.");
          return;
        }
        setOpen(false);
        go("brand", action.jobId);
      } catch (error) {
        if (error instanceof ApiError && (error.status === 403 || error.status === 404)) {
          replaceCard("이 프로젝트는 현재 열 수 없어요.", []);
        }
        setError(error instanceof Error ? error.message : "프로젝트 상태를 확인하지 못했어요.");
      } finally {
        sendingRef.current = false;
        setBusy(false);
      }
      return;
    }
    if (action.support) {
      setSupportOpen(true);
      return;
    }
    if (action.url) {
      window.open(action.url, "_blank", "noopener,noreferrer");
      return;
    }
    if (action.studioId) {
      const studio = studios.find((item) => item.id === action.studioId);
      setOpen(false);
      if (!action.view) request(studio);
      else if (studio) openStudio(studio, Math.max(0, shownWork(studio, action.cut)), "works");
      else go("explore");
      return;
    }
    if (action.page) {
      setOpen(false);
      go(action.page, action.jobId || 0, action.category);
    }
  }

  async function sendSupport(event: React.FormEvent) {
    event.preventDefault();
    const message = supportMessage.trim();
    const email = supportEmail.trim();
    if (busy || sendingRef.current || !message) return;
    const previous = supportRetryRef.current;
    const requestId = previous?.message === message && previous.email === email
      ? previous.id
      : crypto.randomUUID();
    supportRetryRef.current = { message, email, id: requestId };
    sendingRef.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api("chatbot/support", {
        message,
        requestId,
        ...(email ? { email } : {}),
      });
      supportRetryRef.current = null;
      setSupportMessage("");
      setSupportOpen(false);
      setNotice("운영사 고객센터에 문의가 접수되었습니다.");
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content:
            "문의가 운영사 고객센터에 접수되었어요. 담당자가 확인 후 입력하신 이메일로 답변드릴게요.",
        },
      ]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "문의를 접수하지 못했습니다.");
    } finally {
      sendingRef.current = false;
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button
        className="chatbotFab chatbotCami"
        aria-label="업무 도우미 챗봇 열기"
        title="업무 도우미"
        onClick={() => {
          setMessages([GREETING]); setHistoryView(false); setSupportOpen(false);
          setCategoryAction(null);
          setError(""); setNotice("");
          retryQuestions.current = { free: retryQuestions.current.free };
          setOpen(true);
        }}
      >
        <img src={camiLauncher} alt="" />
      </button>
    );
  }

  return (
    <section
      className="chatbotPanel"
      role="dialog"
      aria-label="브랜드 업무 도우미 챗봇"
    >
      <header className="chatbotHeader">
        <div className="chatbotIdentity"><img className="chatbotAvatar" src={camiLauncher} alt="" /><div>
          <strong>업무 도우미</strong>
          <small>빠던 브랜드 파트너</small>
        </div></div>
        <div className="chatbotHeaderActions">
          <button aria-label={historyView ? "새 대화로 돌아가기" : "대화 내역"}
            title={historyView ? "새 대화로 돌아가기" : "대화 내역"} disabled={busy || deletingId !== null || (historyView && historyLoading)}
            onClick={() => showHistory(!historyView)}>
            <History size={20} /><span>{historyView ? "새 대화" : "대화 내역"}</span>
          </button>
          <button
            aria-label="운영사 고객센터 문의 열기"
            title="운영사 고객센터"
            disabled={historyView || busy}
            onClick={() => setSupportOpen((value) => !value)}
          >
            <Headset size={20} />
          </button>
          <button aria-label="챗봇 닫기" disabled={busy || deletingId !== null} onClick={() => setOpen(false)}>
            <X size={20} />
          </button>
        </div>
      </header>

      <div className="chatbotMessages" ref={listRef} aria-live="polite">
        {historyView && <div className="chatbotHistoryTitle"><strong>대화 내역</strong><small>계정에 저장된 최근 질문과 답변이에요.</small></div>}
        {historyView && historyLoading && <p>이전 대화를 불러오고 있어요…</p>}
        {historyView && historyFailed && <div className="chatbotError">이전 대화를 불러오지 못했습니다. <button onClick={loadHistory}>다시 불러오기</button></div>}
        {historyView && historyUnavailable && <p className="chatbotError">현재 대화 저장 기능을 사용할 수 없습니다.</p>}
        {historyView && !historyLoading && !historyFailed && !historyUnavailable && !error && (
          pendingRecovery ? (
            <div className="chatbotNotice" role="status">
              <p>{historyMessages.length === 0
                ? "저장된 대화가 아직 없어요. 이전 질문이 처리 중일 수 있어요."
                : "이전 질문이 아직 내역에 없어요. 처리 중일 수 있어요."}</p>
              <button type="button" onClick={loadHistory}>다시 불러오기</button>
            </div>
          ) : historyMessages.length === 0 && <p>저장된 대화가 없습니다.</p>
        )}
        {(historyView ? historyMessages : messages).map((message, index) => (
          <div key={index} className={`chatbotMessage ${message.role}${!historyView && index === 0 ? " greeting" : ""}`}>
            <div className="chatbotBubble">
              {!historyView && index === 0 && <strong className="chatbotGreetingLabel">빠던 업무 도우미</strong>}
              {message.role === "assistant" ? (
                <div className="chatbotMarkdown">
                  <ReactMarkdown remarkPlugins={[remarkGfm]} components={{
                    a: ({ href, children }) => {
                      let safe = false;
                      try {
                        safe = new URL(href || "").protocol === "https:";
                      } catch {}
                      return safe ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a> : <span>{children}</span>;
                    },
                  }}>{testCopy(message.content)}</ReactMarkdown>
                </div>
              ) : <p>{message.content}</p>}
            </div>
            {!!message.references?.length && (
              <div className="chatbotReferenceSection"><strong>촬영 레퍼런스</strong><div className="chatbotReferences">
                {message.references.map((reference) => (
                  <a
                    key={`${reference.image}-${reference.link}`}
                    href={reference.link}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <img src={reference.image} alt={reference.title} onError={event => {
                      const img = event.currentTarget;
                      if (reference.thumbnail && img.src !== reference.thumbnail) img.src = reference.thumbnail;
                    }} />
                    <span>{reference.title}</span>
                    <small>{reference.source === "google" ? "Google 이미지 · 원본 보기" : "Pinterest에서 보기"} ↗</small>
                  </a>
                ))}
              </div></div>
            )}
            {!message.references?.length && message.referenceSearch && (
              <div className="chatbotReferenceSection">
                <strong>빠던 촬영 예시</strong>
                <small>분위기를 참고해 보세요</small>
                <div className="chatbotReferences">
                  <a href={message.referenceSearch} target="_blank" rel="noreferrer">
                    <img src={photo("A03_MD_001")} alt="캔버스 토트백을 든 모델" />
                    <span>착용 모습 살펴보기</span>
                    <small>Pinterest 검색 ↗</small>
                  </a>
                  <a href={message.referenceSearch} target="_blank" rel="noreferrer">
                    <img src={photo("A03_04_styled")} alt="위에서 찍은 캔버스 토트백" />
                    <span>제품 무드 살펴보기</span>
                    <small>Pinterest 검색 ↗</small>
                  </a>
                </div>
              </div>
            )}
            {(!!message.actions?.length || (message.role === "assistant" && message.turnId)) && (
              <div className="chatbotActions">
                {message.actions?.map((action) => {
                  const studio = action.studioId && studios.find(item => item.id === action.studioId);
                  const work = studio && worksOf(studio)[shownWork(studio, action.cut)];
                  if (work) return (
                    <button type="button" className="chatbotStudioCard" key={studio.id}
                      aria-label={testCopy(action.label)} onClick={() => runAction(action, message)}
                      disabled={busy || deletingId !== null}>
                      <img src={work.src} alt={work.note} />
                      <span><strong>{studio.name}{" "}{action.view && <small className="sampleBadge">테스트</small>}</strong><span>{[work.note, work.cut].filter(Boolean).join(" · ")}</span>
                        {!!action.tags?.length && <small>{action.tags.map((tag) => "#" + tag).join(" ")}</small>}
                        {(studio.portfolioCode || studio.demo) && (
                          <small>{studio.photoSource === "local" ? "포트폴리오 예시" : "AI 생성 포트폴리오 예시"}</small>
                        )}
                        <small>{action.view ? "포트폴리오 보기" : "견적 문의하기"} ↗</small></span>
                    </button>
                  );
                  return (
                  <button
                    className="chatbotAction"
                    key={`${action.label}-${action.studioId || action.jobId || action.url || ""}`}
                    onClick={() => runAction(action, message)}
                    disabled={busy || deletingId !== null}
                  >
                    {testCopy(action.label)}
                  </button>
                  );
                })}
                {message.role === "assistant" && message.turnId && (
                  <button className="chatbotDelete" type="button" disabled={busy || deletingId !== null}
                    aria-label="이 질문과 답변 삭제" onClick={() => deleteTurn(message.turnId!)}>
                    {deletingId === message.turnId ? "삭제 중…" : "대화 삭제"}
                  </button>
                )}
              </div>
            )}
          </div>
        ))}
        {busy && (
          <div className="chatbotMessage assistant pending">
            <div className="chatbotBubble">답변을 준비하고 있어요…</div>
          </div>
        )}
        {notice && <p className="chatbotNotice">{notice}</p>}
        {pendingRecovery && !allowNewQuestion && !historyView && !supportOpen && (
          <div className="chatbotNotice" role="status">
            <p>이전 질문의 응답을 확인하지 못했어요. 저장된 답변을 확인하거나 아래 입력창에서 질문을 보낼 수 있어요.</p>
            <button type="button" onClick={() => showHistory(true)}>대화 내역에서 확인</button>
            <button type="button" onClick={() => {
              delete retryQuestions.current.free;
              setAllowNewQuestion(true);
            }}>새 질문 보내기</button>
          </div>
        )}
        {error && (typeof error === "string" ? (
          <p className="chatbotError">{error}</p>
        ) : (
          <div className="chatbotError chatbotHistoryRecovery">
            <span>{error.message}</span>
            <button type="button" onClick={() => showHistory(true)}>대화 내역 열기</button>
          </div>
        ))}
      </div>

      {historyView ? null : supportOpen ? (
        <form className="chatbotSupport" onSubmit={sendSupport}>
          <strong>운영사 고객센터 문의</strong>
          <input
            type="email"
            aria-label="답변받을 이메일"
            placeholder="답변받을 이메일 (계정 이메일과 다르면 입력)"
            value={supportEmail}
            maxLength={200}
            onChange={(event) => setSupportEmail(event.target.value)}
          />
          <textarea
            aria-label="고객센터 문의 내용"
            placeholder="문의 내용을 입력해 주세요"
            value={supportMessage}
            maxLength={1500}
            rows={4}
            required
            onChange={(event) => setSupportMessage(event.target.value)}
          />
          <div className="chatbotSupportActions">
            <button type="button" onClick={() => setSupportOpen(false)}>
              취소
            </button>
            <button
              className="primary"
              disabled={busy || !supportMessage.trim()}
            >
              문의 접수
            </button>
          </div>
        </form>
      ) : (
        <>
          {categoryAction ? (
            <div className="chatbotQuick chatbotCategories" role="group" aria-label="촬영 분야 선택">
              <div className="chatbotCategoryHeader">
                <strong>{categoryAction === "reference" ? "촬영 레퍼런스 분야" : "스튜디오 추천 분야"}</strong>
                <button type="button" onClick={() => setCategoryAction(null)}>돌아가기</button>
              </div>
              {fashionGroups.map(({ name }) => (
                <button
                  type="button"
                  key={name}
                  disabled={busy}
                  onClick={() => {
                    setCategoryAction(null);
                    void send(`${name} ${CATEGORY_QUESTIONS[categoryAction]}`, categoryAction, name);
                  }}
                >
                  {name}
                </button>
              ))}
            </div>
          ) : (
            <div className="chatbotQuick">
              {QUICK_QUESTIONS.map(({ action, label, question }) => (
                <button
                  type="button"
                  key={action}
                  disabled={busy}
                  onClick={() => {
                    if (action === "reference" || action === "studio") setCategoryAction(action);
                    else void send(question, action);
                  }}
                >
                  {label}<span aria-hidden="true">↗</span>
                </button>
              ))}
            </div>
          )}
          <form
            className="chatbotForm"
            onSubmit={(event) => {
              event.preventDefault();
              send(input);
            }}
          >
            <ChatbotVoiceInput
              onText={(text) => setInput((draft) => {
                const separator = draft && !/\s$/.test(draft) ? " " : "";
                return (draft + separator + text).slice(0, MAX_QUESTION_LENGTH);
              })}
              disabled={busy}
            >
              <textarea
                aria-label="챗봇에게 질문하기"
                placeholder="예: 따뜻한 무드의 식품 컷 레퍼런스 찾아줘"
                value={input}
                maxLength={MAX_QUESTION_LENGTH}
                rows={2}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    send(input);
                  }
                }}
              />
            </ChatbotVoiceInput>
            <button
              className="primary"
              disabled={busy || !input.trim()}
              aria-label="질문 보내기"
            >
              <Send size={18} />
            </button>
          </form>
        </>
      )}
      <small className="chatbotNote">
        레퍼런스를 직접 입력하면 Google 이미지에서 Pinterest 핀을 찾아요.
        승인·반려는 해당 화면에서 진행해 주세요.
      </small>
    </section>
  );
}
import { worksOf } from "../components/studio";
