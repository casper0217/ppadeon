import { useEffect, useState } from "react";
import { api, ApiError } from "../api";

type Board = { id: string; name: string };
type Pin = { id: string; title: string; image: string | null; link: string };
type Page<T> = { items: T[]; cursor: string | null };
type Connection = { available: boolean; connected: boolean };

function readPinterestReturn() {
  const url = new URL(window.location.href);
  const state = url.searchParams.get("state");
  if (url.pathname !== "/brand" || !state?.startsWith("ppa-pinterest-")) return null;
  const code = url.searchParams.get("code") ?? "";
  for (const name of ["state", "code", "error", "error_description", "error_uri"]) {
    url.searchParams.delete(name);
  }
  window.history.replaceState(window.history.state, "", url);
  return { state, code };
}

const authorization = readPinterestReturn();
export const pinterestReturning = authorization !== null;
let completion: Promise<{ connected: boolean }> | undefined;

const emptyPage = { items: [], cursor: null };

export default function PinterestReferences({ onClose }: { onClose: () => void }) {
  const [connection, setConnection] = useState<Connection>();
  const [boards, setBoards] = useState<Page<Board>>(emptyPage);
  const [board, setBoard] = useState<Board>();
  const [pins, setPins] = useState<Page<Pin>>(emptyPage);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  const more = (cursor: string | null) => cursor ? "?" + new URLSearchParams({ cursor }) : "";

  async function perform(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        setConnection({ available: true, connected: false });
        setBoard(undefined);
        setBoards(emptyPage);
        setPins(emptyPage);
      }
      setError(failure instanceof ApiError ? failure.message : "Pinterest에 연결하지 못했어요. 다시 시도해 주세요.");
    } finally {
      setBusy(false);
    }
  }

  async function loadBoards(cursor: string | null = null) {
    const page: Page<Board> = await api("pinterest/boards" + more(cursor));
    setBoards(previous => ({
      items: cursor ? [...previous.items, ...page.items.filter(item => !previous.items.some(b => b.id === item.id))] : page.items,
      cursor: page.cursor,
    }));
  }

  async function loadPins(selected: Board, cursor: string | null = null) {
    const page: Page<Pin> = await api(`pinterest/boards/${selected.id}/pins` + more(cursor));
    setPins(previous => ({
      items: cursor ? [...previous.items, ...page.items.filter(item => !previous.items.some(pin => pin.id === item.id))] : page.items,
      cursor: page.cursor,
    }));
    setBoard(selected);
  }

  async function loadConnection() {
    const current: Connection = await api("pinterest/status");
    setConnection(current);
    if (current.connected) await loadBoards();
  }

  useEffect(() => {
    void perform(async () => {
      try {
        if (authorization && !completion) {
          completion = api("pinterest/complete", authorization);
          const result = await completion;
          if (!result.connected) setError("Pinterest 계정 연결이 취소됐어요.");
        }
      } finally {
        await loadConnection();
      }
    });
  }, []);

  return (
    <section className="chatbotPinterest" aria-label="Pinterest 촬영 레퍼런스" aria-busy={busy}>
      <div className="chatbotCategoryHeader">
        <strong>Pinterest 촬영 레퍼런스</strong>
        <button type="button" onClick={onClose}>돌아가기</button>
      </div>
      {error && <p className="chatbotError" role="alert">{error}</p>}
      {busy && <p role="status">Pinterest 정보를 불러오는 중이에요…</p>}
      {!busy && !connection && <button type="button" onClick={() => perform(loadConnection)}>다시 시도</button>}
      {connection && !connection.available && <p>이 서버의 Pinterest 계정 연결은 아직 준비되지 않았어요.</p>}
      {connection?.available && !connection.connected && (
        <>
          <p>계정을 연결하면 공개 보드의 핀을 촬영 레퍼런스로 볼 수 있어요.</p>
          <button className="chatbotAction" type="button" disabled={busy} onClick={() => perform(async () => {
            const { url } = await api("pinterest/connect", {});
            window.location.assign(url);
          })}>Pinterest 계정 연결</button>
        </>
      )}
      {connection?.connected && (
        <>
          <button className="chatbotAction" type="button" disabled={busy} onClick={() => perform(async () => {
            await api("pinterest/disconnect", {});
            setConnection({ available: true, connected: false });
            setBoard(undefined);
            setBoards(emptyPage);
            setPins(emptyPage);
          })}>계정 연결 해제</button>
          {board ? (
            <>
              <div className="chatbotCategoryHeader">
                <strong>{board.name}</strong>
                <button type="button" disabled={busy} onClick={() => { setBoard(undefined); setPins(emptyPage); }}>보드 목록</button>
              </div>
              {!pins.items.length && !busy && <p>이 페이지에 표시할 핀이 없어요.</p>}
              <div className="chatbotReferences">
                {pins.items.map(pin => (
                  <a key={pin.id} href={pin.link} target="_blank" rel="noreferrer">
                    {pin.image && <img src={pin.image} alt="" loading="lazy" />}
                    <span>{pin.title}</span>
                    <small>Pinterest에서 원본 보기 ↗</small>
                  </a>
                ))}
              </div>
              {pins.cursor && <button className="chatbotAction" type="button" disabled={busy}
                onClick={() => perform(() => loadPins(board, pins.cursor))}>핀 더 보기</button>}
            </>
          ) : (
            <>
              <strong>공개 보드 선택</strong>
              {!boards.items.length && !busy && <p>이 페이지에 표시할 보드가 없어요.</p>}
              {boards.items.map(item => (
                <button className="chatbotAction" type="button" key={item.id} disabled={busy}
                  onClick={() => perform(() => loadPins(item))}>{item.name}</button>
              ))}
              {boards.cursor && <button className="chatbotAction" type="button" disabled={busy}
                onClick={() => perform(() => loadBoards(boards.cursor))}>보드 더 보기</button>}
              {error && !boards.items.length && <button type="button" disabled={busy}
                onClick={() => perform(() => loadBoards())}>보드 다시 불러오기</button>}
            </>
          )}
        </>
      )}
    </section>
  );
}
