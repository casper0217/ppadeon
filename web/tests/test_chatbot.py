from contextlib import contextmanager
from datetime import date
from uuid import uuid4
import pytest


def _clients(tmp_path, monkeypatch):
    monkeypatch.setenv("PPA_DATA", str(tmp_path))
    monkeypatch.setenv("PPA_DEMO", "1")
    import server
    from backend import core

    monkeypatch.setattr(core, "DATA", tmp_path)
    server.init()

    from fastapi.testclient import TestClient

    def client(user_id=None):
        c = TestClient(server.app, headers={"x-ppadeon": "web"})
        if user_id:
            assert (
                c.post("/api/auth", json={"mode": "demo", "id": user_id}).status_code
                == 200
            )
        return c

    return client


@pytest.mark.parametrize("committed", [False, True])
def test_save_retry_reuses_model_answer(tmp_path, monkeypatch, committed):
    psycopg = pytest.importorskip("psycopg")
    client = _clients(tmp_path, monkeypatch)(9)
    from backend import chatbot

    rows = []
    calls = []
    transactions = []

    class History:
        def execute(self, statement, params=()):
            self.row = None
            if "SELECT id, question" in statement:
                self.row = rows[0] if rows else None
            if "INSERT INTO chat_turns" in statement:
                self.pending = {
                    "id": 1, "question": params[2],
                    "response": params[3].obj, "deleted_at": None,
                }
                self.row = self.pending
            return self

        def fetchone(self):
            return self.row

    @contextmanager
    def history():
        db = History()
        transactions.append(db)
        yield db
        first = len(transactions) == 1
        if hasattr(db, "pending") and (committed or not first):
            rows.append(db.pending)
        if first:
            raise psycopg.OperationalError("simulated connection loss")

    def answer(*args):
        calls.append(args)
        return "검증용 답변"

    monkeypatch.setattr(chatbot, "_history_enabled", lambda: True)
    monkeypatch.setattr(chatbot, "_history_transaction", history)
    monkeypatch.setattr(chatbot, "_ask_llm", answer)
    payload = {"message": "저장 재시도 검증", "requestId": str(uuid4())}
    for _ in range(2):
        response = client.post("/api/chatbot", json=payload)
        assert response.status_code == 200
        assert response.json()["turnId"] == 1
    assert len(calls) == len(rows) == 1


def test_brand_chatbot_uses_only_own_projects(tmp_path, monkeypatch):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot, core

    brand, studio, anonymous = client(9), client(1), client()
    with core.transaction() as db:
        db.execute("INSERT INTO users(id,name,role) VALUES(20,'별도 브랜드','brand')")
        db.execute(
            "INSERT INTO jobs(brand,studio,doc) VALUES(?,?,?)",
            (20, 1, core.encode({"title": "타 브랜드 비공개 캠페인", "status": "견적 검토"})),
        )
    today = str(date.today())
    job = {
        "action": "new",
        "title": "챗봇 테스트 캠페인",
        "studio": 1,
        "budget": "협의",
        "criteria": "white",
        "cuts": "정면",
        "sample": today,
        "shoot": today,
        "due": today,
    }
    created = brand.post("/api/job", json=job)
    assert created.status_code == 200, created.text

    captured = {}

    def fake_ask(instructions, history, message):
        captured.update(instructions=instructions, history=history, message=message)
        return "견적 요청 상태입니다."

    monkeypatch.setattr(chatbot, "_ask_llm", fake_ask)
    response = brand.post(
        "/api/chatbot",
        json={
            "message": "내 프로젝트 상태 알려줘",
            "history": [{"role": "assistant", "content": "안녕하세요"}],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["answer"] == "견적 요청 상태입니다."
    assert "챗봇 테스트 캠페인" in captured["instructions"]
    assert "타 브랜드 비공개 캠페인" not in captured["instructions"]
    assert "견적 요청" in captured["instructions"]
    assert captured["message"] == "내 프로젝트 상태 알려줘"
    assert any(action["page"] == "brand" for action in response.json()["actions"])

    for account in (studio, anonymous):
        denied = account.post("/api/chatbot", json={"message": "안녕"})
        assert denied.status_code == 403


def test_chatbot_requires_api_key(tmp_path, monkeypatch):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot

    monkeypatch.setattr(chatbot, "_provider", lambda: "gemini")
    monkeypatch.setattr(chatbot, "_gemini_api_key", lambda: "")
    response = client(9).post("/api/chatbot", json={"message": "안녕"})
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]


@pytest.mark.parametrize("change", ["logout", "disabled"])
def test_chatbot_rechecks_access_after_slow_model(tmp_path, monkeypatch, change):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot, core

    brand = client(9)
    def revoke_during_model(*_):
        with core.transaction() as db:
            if change == "logout":
                db.execute("DELETE FROM sessions WHERE uid=?", (9,))
            else:
                db.execute("UPDATE users SET active=0 WHERE id=?", (9,))
        return "더 이상 표시되면 안 되는 답변"

    monkeypatch.setattr(chatbot, "_ask_llm", revoke_during_model)
    result = brand.post("/api/chatbot", json={"message": "접근 만료 시험"})
    assert result.status_code == 403
    assert "더 이상 표시되면 안 되는 답변" not in result.text


def test_reject_malformed_request_id_before_calling_model(tmp_path, monkeypatch):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot
    called = []
    monkeypatch.setattr(chatbot, "_ask_llm", lambda *_: called.append(True))
    result = client(9).post("/api/chatbot", json={"message": "요청 ID 시험", "requestId": "-" * 36})
    assert result.status_code == 422
    assert not called


def test_dotenv_value_reads_vscode_env_file(tmp_path, monkeypatch):
    from backend import chatbot

    (tmp_path / ".env").write_text(
        '# local only\nOPENAI_API_KEY="local-test-key"\nPPA_OPENAI_MODEL=test-model\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(chatbot, "ROOT", tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("PPA_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("PPA_OPENAI_MODEL", raising=False)
    assert chatbot._api_key() == "local-test-key"
    assert chatbot._model() == "test-model"


def test_extract_text_from_responses_payload():
    from backend.chatbot import _extract_text

    assert _extract_text({"output_text": " 답변 "}) == "답변"
    assert (
        _extract_text(
            {"output": [{"content": [{"type": "output_text", "text": "답변"}]}]}
        )
        == "답변"
    )


def test_chatbot_essential_feature_actions(tmp_path, monkeypatch):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot

    captured = {}

    def fake_ask(instructions, history, message):
        captured["instructions"] = instructions
        return "추천 결과입니다."

    monkeypatch.setattr(chatbot, "_ask_llm", fake_ask)
    monkeypatch.setattr(chatbot, "_pinterest_references", lambda query: [])
    brand = client(9)

    reference = brand.post(
        "/api/chatbot",
        json={"message": "미니멀한 화장품 컷 무드 레퍼런스 찾아줘"},
    )
    assert reference.status_code == 200, reference.text
    assert any(
        action.get("url", "").startswith("https://kr.pinterest.com/search/pins/?q=")
        for action in reference.json()["actions"]
    )
    assert reference.json()["references"] == []

    studio = brand.post(
        "/api/chatbot",
        json={"message": "뷰티 스튜디오 추천하고 견적 문의 연결해줘"},
    )
    assert studio.status_code == 200, studio.text
    assert "스튜디오 온도" in captured["instructions"]
    assert any(action.get("studioId") == 1 for action in studio.json()["actions"])
    assert any(action.get("page") == "explore" for action in studio.json()["actions"])
    assert any(action.get("support") is True for action in studio.json()["actions"])


def test_brand_support_inquiry_reaches_admin_inbox(tmp_path, monkeypatch):
    client = _clients(tmp_path, monkeypatch)
    brand, studio, admin = client(9), client(1), client(10)

    response = brand.post(
        "/api/chatbot/support",
        json={"message": "견적 화면에서 오류가 나요", "email": "brand@example.test"},
    )
    assert response.status_code == 200, response.text
    inquiries = admin.get("/api/state").json()["inquiries"]
    assert inquiries[0]["company"] == "모노 브랜드"
    assert inquiries[0]["email"] == "brand@example.test"
    assert "브랜드 고객센터" in inquiries[0]["message"]
    assert "견적 화면에서 오류가 나요" in inquiries[0]["message"]

    denied = studio.post(
        "/api/chatbot/support",
        json={"message": "문의", "email": "studio@example.test"},
    )
    assert denied.status_code == 403


def test_support_retry_records_one_inquiry_and_rolls_back_failed_reservation(tmp_path, monkeypatch):
    from uuid import uuid4

    from fastapi import HTTPException
    from backend import chatbot, core

    client = _clients(tmp_path, monkeypatch)
    brand, admin = client(9), client(10)
    path = "/api/chatbot/support"
    payload = {
        "requestId": str(uuid4()),
        "email": "brand@example.test",
        "message": "견적 문의가 처리됐는지 확인해 주세요.",
    }

    def fail_limit(*args):
        raise HTTPException(429, "테스트 접수 제한")

    with monkeypatch.context() as patch:
        patch.setattr(chatbot, "_check_rate_limit", fail_limit)
        assert brand.post(path, json=payload).status_code == 429
    with core.transaction() as db:
        assert db.execute("SELECT count(*) AS n FROM support_request_receipts").fetchone()["n"] == 0
    assert admin.get("/api/state").json()["inquiries"] == []

    assert brand.post(path, json=payload).status_code == 200
    with monkeypatch.context() as patch:
        patch.setattr(chatbot, "_check_rate_limit", fail_limit)
        assert brand.post(path, json=payload).status_code == 200
    assert brand.post(path, json={**payload, "message": "수정된 내용"}).status_code == 409
    assert len(admin.get("/api/state").json()["inquiries"]) == 1

    assert brand.post(path, json={**payload, "requestId": str(uuid4())}).status_code == 200
    assert len(admin.get("/api/state").json()["inquiries"]) == 2


def test_gemini_dotenv_and_payload(tmp_path, monkeypatch):
    from backend import chatbot

    (tmp_path / ".env").write_text(
        "GEMINI_API_KEY=local-gemini-key\nPPA_GEMINI_MODEL=gemini-test\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(chatbot, "ROOT", tmp_path)
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "PPA_GEMINI_API_KEY",
                 "PPA_GEMINI_MODEL", "PPA_CHATBOT_PROVIDER",
                 "OPENAI_API_KEY", "PPA_OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert chatbot._gemini_api_key() == "local-gemini-key"
    assert chatbot._gemini_model() == "gemini-test"
    assert chatbot._provider() == "gemini"
    payload = {"candidates": [{"content": {"parts": [
        {"text": "생각", "thought": True}, {"text": " 답변 "}]}}]}
    assert chatbot._extract_gemini_text(payload) == "답변"


def test_muse_provider_priority(tmp_path, monkeypatch):
    from backend import chatbot

    (tmp_path / ".env").write_text(
        "MODEL_API_KEY=local-muse-key\nGEMINI_API_KEY=local-gemini-key\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(chatbot, "ROOT", tmp_path)
    for name in ("MODEL_API_KEY", "PPA_MUSE_API_KEY", "PPA_MUSE_MODEL",
                 "GEMINI_API_KEY", "GOOGLE_API_KEY", "PPA_GEMINI_API_KEY",
                 "PPA_CHATBOT_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    assert chatbot._provider() == "muse"
    assert chatbot._muse_model() == "muse-spark-1.3"
    monkeypatch.setenv("PPA_CHATBOT_PROVIDER", "gemini")
    assert chatbot._provider() == "gemini"


def test_pinterest_references_fetch_images(monkeypatch):
    from backend import chatbot

    monkeypatch.setenv("PINTEREST_ACCESS_TOKEN", "test-token")
    chatbot._pinterest_cache.clear()
    calls = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"items": [
                {"id": "1", "title": "무드 A", "media": {"images": {
                    "600x": {"url": "https://i.pinimg.com/a.jpg"}}}},
                {"id": "2", "title": "무드 B", "link": "https://example.test/pin",
                 "media": {"images": {"originals": {"url": "https://i.pinimg.com/b.jpg"}}}},
                {"id": "3", "title": "이미지 없음", "media": {"images": {}}},
            ]}

    def fake_get(url, headers, params, timeout):
        calls.update(url=url, headers=headers, params=params)
        return FakeResponse()

    monkeypatch.setattr(chatbot.httpx, "get", fake_get)
    refs = chatbot._pinterest_references("미니멀 화장품")
    assert [r["image"] for r in refs] == [
        "https://i.pinimg.com/a.jpg", "https://i.pinimg.com/b.jpg"]
    assert refs[0]["link"] == "https://kr.pinterest.com/pin/1/"
    assert calls["headers"]["Authorization"] == "Bearer test-token"
    assert calls["params"]["term"] == "미니멀 화장품"
    # second call is served from cache
    calls.clear()
    assert chatbot._pinterest_references("미니멀 화장품") == refs
    assert calls == {}
    monkeypatch.delenv("PINTEREST_ACCESS_TOKEN")
    monkeypatch.setattr(chatbot, "_setting", lambda name, default="": "")
    assert chatbot._pinterest_references("다른 검색") == []


def test_matched_studios_cheap_and_own_quote():
    from backend.chatbot import _matched_studios

    studios = [
        {"id": 1, "name": "가", "category": "뷰티", "city": "서울",
         "startingPrice": 300, "services": []},
        {"id": 2, "name": "나", "category": "패션", "city": "부산",
         "startingPrice": 100, "services": []},
    ]
    assert [s["id"] for s in _matched_studios("싼 곳 추천해줘", studios)] == [2, 1]
    assert _matched_studios("내 견적 얼마야?", studios) == []


def test_matched_studios_rank_by_match_then_price():
    from backend.chatbot import _matched_studios

    studios = [
        {"id": 1, "category": "뷰티", "city": "부산", "startingPrice": 300},
        {"id": 2, "category": "뷰티", "city": "부산", "startingPrice": 100},
        {"id": 3, "category": "뷰티", "city": "서울", "startingPrice": 500},
        {"id": 4, "category": "뷰티", "city": "부산", "startingPrice": None},
        {"id": 5, "category": "패션", "city": "부산", "startingPrice": 50},
    ]
    for studio in studios:
        studio.update(name="촬영팀", services=[])

    result = _matched_studios("서울 뷰티 스튜디오 추천해줘", studios)
    assert [studio["id"] for studio in result] == [3, 2, 1]


def test_reference_search_does_not_offer_unrelated_studios():
    from urllib.parse import parse_qs, urlparse
    from backend.chatbot import _actions

    studio = {"id": 1, "name": "온도", "category": "뷰티", "city": "서울",
              "startingPrice": 100, "services": []}
    actions = _actions("아이보리 니트 촬영 레퍼런스를 찾을 검색어를 추천해줘", [], [studio])
    assert not any(action.get("studioId") or action.get("page") == "explore" for action in actions)
    query = parse_qs(urlparse(actions[0]["url"]).query)["q"][0]
    assert query == "아이보리 니트 촬영"


def test_reference_and_studio_request_both_offer_actions():
    from backend.chatbot import _actions

    studio = {"id": 1, "name": "온도", "category": "뷰티", "city": "서울",
              "startingPrice": 100, "services": []}
    actions = _actions("뷰티 레퍼런스와 스튜디오 추천해줘", [], [studio])
    assert any(action.get("url") for action in actions)
    assert any(action.get("studioId") == 1 for action in actions)


def test_rate_limit_buckets_separate():
    from backend import chatbot

    chatbot._rate_hits.clear()


def test_ollama_chat_and_unavailable_server(tmp_path, monkeypatch):
    from backend import chatbot

    monkeypatch.setattr(chatbot, "ROOT", tmp_path)
    monkeypatch.setenv("PPA_CHATBOT_PROVIDER", "ollama")
    monkeypatch.setenv("PPA_OLLAMA_MODEL", "local-test")
    captured = {}

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "촬영 무드를 안내합니다."}}

    def respond(url, json, timeout):
        captured.update(url=url, body=json, timeout=timeout)
        return Response()

    monkeypatch.setattr(chatbot.httpx, "post", respond)
    answer = chatbot._ask_llm("브랜드 도우미", [], "레퍼런스 찾아줘")
    assert answer == "촬영 무드를 안내합니다."
    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["body"]["model"] == "local-test"
    assert captured["body"]["messages"][-1]["content"] == "레퍼런스 찾아줘"

    def unavailable(*args, **kwargs):
        raise chatbot.httpx.ConnectError("unavailable")

    monkeypatch.setattr(chatbot.httpx, "post", unavailable)
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        chatbot._ask_llm("브랜드 도우미", [], "안녕하세요")
    assert error.value.status_code == 503
    for _ in range(chatbot.RATE_LIMIT):
        chatbot._check_rate_limit(777, "support")
    chatbot._check_rate_limit(777, "chat")  # must not raise
    chatbot._rate_hits.clear()


def test_pinterest_link_hostname_allowlist(monkeypatch):
    from backend import chatbot

    payload = {"items": [{
        "id": "123", "title": "t",
        "link": "https://pinterest.com.evil.com/phish",
        "media": {"images": {"600x": {"url": "https://i.pinimg.com/a.jpg"}}},
    }]}
    class Resp:
        def raise_for_status(self): pass
        def json(self): return payload
    monkeypatch.setattr(chatbot, "_setting", lambda name: "token")
    monkeypatch.setattr(chatbot.httpx, "get", lambda *a, **k: Resp())
    chatbot._pinterest_cache.clear()
    refs = chatbot._pinterest_references("테스트 쿼리 유니크")
    assert refs and refs[0]["link"] == "https://kr.pinterest.com/pin/123/"
