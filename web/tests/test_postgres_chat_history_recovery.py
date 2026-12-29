"""Edge regression against a disposable local PostgreSQL history database."""

import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import pytest
from argon2 import PasswordHasher

from test_postgres_upload_recovery import WEB, postgres_cluster, web_process


COMMITTED_QUESTION = "전달 지연 검증용 가상 질문"
PENDING_QUESTION = "생성 지연 검증용 가상 질문"
REPLAY_QUESTION = "두 탭 동시 재시도 검증용 가상 질문"
CONFLICTING_QUESTION = "같은 요청 ID로 바꿔 보낸 가상 질문"
DELAYED_DELETED_QUESTION = "삭제 후 성공 응답 도착 검증용 가상 질문"
STATUS_RETRY_QUESTION = "상태 확인 실패 뒤 재시도할 가상 질문"
STATUS_RELOAD_QUESTION = "상태 확인 실패 뒤 새로고침할 가상 질문"
STATUS_HISTORY_QUESTION = "상태 확인 실패 뒤 내역에서 찾을 가상 질문"
STATUS_HISTORY_RETRY_QUESTION = "내역 조회 실패 뒤 다시 불러올 가상 질문"
TRACKED_QUESTIONS = {
    COMMITTED_QUESTION, PENDING_QUESTION, REPLAY_QUESTION, CONFLICTING_QUESTION,
    DELAYED_DELETED_QUESTION, STATUS_RETRY_QUESTION, STATUS_RELOAD_QUESTION,
    STATUS_HISTORY_QUESTION, STATUS_HISTORY_RETRY_QUESTION,
}


def test_chat_history_delete_and_lookup_recovery_in_edge(monkeypatch):
    binaries = os.getenv("PPA_TEST_POSTGRES_BIN")
    if not binaries or os.getenv("PPA_TEST_CHAT_HISTORY_EDGE") != "1":
        pytest.skip("Set PPA_TEST_POSTGRES_BIN and PPA_TEST_CHAT_HISTORY_EDGE=1 for isolated Edge testing")
    assert (WEB / "build24/index.html").is_file(), "Build the web app before running the Edge regression"
    monkeypatch.setenv("PPA_SUPPORT_SUPABASE_TEST", "0")
    with TemporaryDirectory(prefix="ppa-chat-history-recovery-") as temp:
        folder = Path(temp)
        with postgres_cluster(
            folder, Path(binaries).resolve(), os.environ["PPA_TEST_OPENSSL"],
        ) as (db, dsn, certificate):
            data = folder / "app"
            data.mkdir()
            (data / ".env.demo-db.json").write_text(json.dumps({"dsn": dsn}), encoding="utf-8")
            (data / "supabase-ca.crt").write_bytes(certificate.read_bytes())
            tokens = {}
            users = {}
            other_login = {"email": "other-brand@example.test", "password": secrets.token_urlsafe(24)}
            for label in ("owner", "other", "studio"):
                token = secrets.token_hex(32)
                role = "studio" if label == "studio" else "brand"
                user = db.execute(
                    "INSERT INTO ppadeon_demo_app.users(name,role,profile) VALUES(%s,%s,%s) RETURNING id",
                    ("가상 스튜디오" if label == "studio" else "동명 가상 브랜드", role,
                     json.dumps({"cover": "/photos/samples/A03_01_main.webp"} if label == "studio" else {})),
                ).fetchone()[0]
                db.execute(
                    "INSERT INTO ppadeon_demo_app.sessions(token,uid,expires) VALUES(%s,%s,%s)",
                    (hashlib.sha256(token.encode()).hexdigest(), user, time.time() + 600),
                )
                tokens[label] = token
                users[label] = user
            tokens["answerOwner"] = secrets.token_hex(32)
            db.execute(
                "INSERT INTO ppadeon_demo_app.sessions(token,uid,expires) VALUES(%s,%s,%s)",
                (hashlib.sha256(tokens["answerOwner"].encode()).hexdigest(), users["owner"], time.time() + 600),
            )
            db.execute(
                "UPDATE ppadeon_demo_app.users SET email=%s,pw=%s WHERE id=%s",
                (other_login["email"], PasswordHasher().hash(other_login["password"]), users["other"]),
            )
            turns = {}
            for label, role, question in (
                ("delete", "owner", "가상 삭제 대상 질문"),
                ("keep", "owner", "가상 유지 대상 질문"),
                ("other", "other", "다른 계정의 가상 질문"),
                ("tabReload", "owner", "두 탭 다시 불러오기 질문"),
                ("tabRetry", "owner", "두 탭 삭제 재시도 질문"),
            ):
                turns[label] = db.execute(
                    """INSERT INTO ppadeon_demo_app.chat_turns(brand_id,question,response)
                       VALUES(%s,%s,%s) RETURNING id""",
                    (users[role], question, json.dumps({"answer": question + "의 답변"})),
                ).fetchone()[0]

            script = WEB / "tests/browser/chatbot-history-recovery.mjs"
            with web_process(data, "", "chat-history-edge", worker=__file__) as (server, _, log):
                result = subprocess.run(
                    ["node", str(script)], cwd=WEB, timeout=120,
                    env=dict(os.environ, PPA_HISTORY_TEST_URL=server, PPA_HISTORY_TEST_TOKENS=json.dumps(tokens),
                             PPA_HISTORY_TEST_TURNS=json.dumps(turns), PPA_HISTORY_TEST_USERS=json.dumps(users),
                             PPA_HISTORY_TEST_OTHER_LOGIN=json.dumps(other_login),
                             PPA_HISTORY_TEST_FAULT=str(data / "fail-history-read"), TEMP=temp, TMP=temp),
                )
                if result.returncode:
                    print(log.read_text(encoding="utf-8", errors="replace")[-4000:])
                    pytest.fail("Edge history recovery regression failed")
            rows = {
                row[0]: row[1:] for row in db.execute(
                    "SELECT id,question,response,deleted_at FROM ppadeon_demo_app.chat_turns WHERE id=ANY(%s)",
                    (list(turns.values()),),
                )
            }
            for label in ("delete", "tabReload", "tabRetry"):
                assert rows[turns[label]][:2] == (None, None) and rows[turns[label]][2] is not None
            assert rows[turns["keep"]] == (
                "가상 유지 대상 질문", {"answer": "가상 유지 대상 질문의 답변"}, None,
            )
            assert rows[turns["other"]] == (
                "다른 계정의 가상 질문", {"answer": "다른 계정의 가상 질문의 답변"}, None,
            )
            assert db.execute(
                "SELECT count(*) FROM ppadeon_demo_app.sessions WHERE token=%s",
                (hashlib.sha256(tokens["owner"].encode()).hexdigest(),),
            ).fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM ppadeon_demo_app.inquiries").fetchone()[0] == 1
            print("PostgreSQL confirmed: only the targeted questions and answers were erased")
            assert db.execute(
                "SELECT brand_id,question,response->>'answer' FROM ppadeon_demo_app.chat_turns WHERE question=ANY(%s)",
                ([COMMITTED_QUESTION, PENDING_QUESTION],),
            ).fetchall() == [(users["owner"], COMMITTED_QUESTION, COMMITTED_QUESTION + "의 모의 답변")]
            assert (data / "answer-model-calls").read_text(encoding="utf-8").splitlines() == [
                REPLAY_QUESTION, REPLAY_QUESTION, DELAYED_DELETED_QUESTION,
                COMMITTED_QUESTION, PENDING_QUESTION, STATUS_RETRY_QUESTION, STATUS_RELOAD_QUESTION,
                STATUS_HISTORY_QUESTION, STATUS_HISTORY_RETRY_QUESTION,
            ]
            print("PostgreSQL confirmed: one mock call per question, one saved only for the first account, zero after logout")
            request_id = UUID((data / "replay-request-id").read_text(encoding="utf-8"))
            new_request_id = UUID((data / "new-question-request-id").read_text(encoding="utf-8"))
            assert request_id != new_request_id
            assert (data / "replay-lock-attempts").read_text(encoding="utf-8").splitlines() == ["lock"] * 5
            assert db.execute(
                """SELECT request_id,brand_id,question,response->>'answer',response IS NULL,deleted_at IS NOT NULL
                   FROM ppadeon_demo_app.chat_turns
                   WHERE request_id=ANY(%s) OR question=ANY(%s) ORDER BY id""",
                ([request_id, new_request_id], [REPLAY_QUESTION, CONFLICTING_QUESTION]),
            ).fetchall() == [
                (request_id, users["owner"], REPLAY_QUESTION, REPLAY_QUESTION + "의 모의 답변", False, False),
                (new_request_id, users["owner"], None, None, True, True),
            ]
            print("PostgreSQL confirmed: deleted request was not regenerated; the other turn is unchanged")
            delayed_deleted_id = int((data / "delayed-deleted-turn-id").read_text(encoding="utf-8"))
            assert db.execute(
                "SELECT brand_id,question,response,deleted_at IS NOT NULL FROM ppadeon_demo_app.chat_turns WHERE id=%s",
                (delayed_deleted_id,),
            ).fetchone() == (users["owner"], None, None, True)
            status_retry_id = UUID((data / "status-retry-request-id").read_text(encoding="utf-8"))
            status_reload_id = UUID((data / "status-reload-request-id").read_text(encoding="utf-8"))
            status_history_id = UUID((data / "status-history-request-id").read_text(encoding="utf-8"))
            status_history_retry_id = UUID((data / "status-history-retry-request-id").read_text(encoding="utf-8"))
            assert db.execute(
                """SELECT request_id,brand_id,question,response->>'answer',deleted_at
                   FROM ppadeon_demo_app.chat_turns WHERE request_id=ANY(%s) OR question=ANY(%s) ORDER BY id""",
                ([status_retry_id, status_reload_id, status_history_id, status_history_retry_id],
                 [STATUS_RETRY_QUESTION, STATUS_RELOAD_QUESTION, STATUS_HISTORY_QUESTION, STATUS_HISTORY_RETRY_QUESTION]),
            ).fetchall() == [
                (status_retry_id, users["other"], STATUS_RETRY_QUESTION, STATUS_RETRY_QUESTION + "의 모의 답변", None),
                (status_reload_id, users["other"], STATUS_RELOAD_QUESTION, STATUS_RELOAD_QUESTION + "의 모의 답변", None),
                (status_history_id, users["other"], STATUS_HISTORY_QUESTION, STATUS_HISTORY_QUESTION + "의 모의 답변", None),
                (status_history_retry_id, users["other"], STATUS_HISTORY_RETRY_QUESTION,
                 STATUS_HISTORY_RETRY_QUESTION + "의 모의 답변", None),
            ]
            print("PostgreSQL confirmed: retry, reload, and history recovery each left one model call and saved row")
    assert not folder.exists()
    print("Temporary PostgreSQL and test data removed")


def worker(port):
    import psycopg
    import uvicorn
    from contextlib import contextmanager
    from backend import chatbot, storage

    data = Path(os.environ["PPA_DATA"])
    flag = data / "fail-history-read"
    status_fault = data / "fail-turn-status"
    history_transaction = chatbot._history_transaction
    storage.check_bucket = lambda: None
    chatbot._pinterest_references = lambda _query: []

    def wait_for_release(case):
        (data / f"{case}-model-started").touch()
        deadline = time.monotonic() + 35
        while not (data / f"release-{case}-model").exists():
            if time.monotonic() >= deadline:
                raise TimeoutError("The test did not release the mock model")
            time.sleep(0.03)

    def mock_model(_instructions, _history, message):
        if message not in TRACKED_QUESTIONS:
            return "외부 모델을 사용하지 않는 가상 답변입니다."
        call_log = data / "answer-model-calls"
        repeated = (message == REPLAY_QUESTION and call_log.exists()
                    and REPLAY_QUESTION in call_log.read_text(encoding="utf-8").splitlines())
        with call_log.open("a", encoding="utf-8") as calls:
            calls.write(message + "\n")
        if message == PENDING_QUESTION:
            wait_for_release("pending")
        if message == REPLAY_QUESTION:
            wait_for_release("replay")
        if repeated:
            return message + "의 두 번째 모의 답변"
        return message + "의 모의 답변"

    chatbot._ask_llm = mock_model

    class ReadFault:
        def __init__(self, db):
            self.db = db

        def execute(self, query, args=()):
            if query.startswith("SELECT deleted_at FROM chat_turns WHERE id=? AND brand_id=?") and status_fault.exists():
                status_fault.unlink()
                raise psycopg.OperationalError("synthetic turn status failure after commit")
            if "ORDER BY id DESC LIMIT 100" in query and "chat_turns" in query and flag.exists():
                flag.unlink()
                raise psycopg.OperationalError("synthetic history listing failure")
            if "pg_advisory_xact_lock" in query:
                replay_id = data / "replay-request-id"
                if replay_id.exists() and args[1] == replay_id.read_text(encoding="utf-8"):
                    with (data / "replay-lock-attempts").open("a", encoding="utf-8") as attempts:
                        attempts.write("lock\n")
            return self.db.execute(query, args)

    @contextmanager
    def history():
        with history_transaction() as db:
            yield ReadFault(db)

    chatbot._history_transaction = history
    from server import app

    uvicorn.run(app, host="127.0.0.1", port=int(port), access_log=False)


if __name__ == "__main__":
    worker(sys.argv[1])
