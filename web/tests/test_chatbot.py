from contextlib import contextmanager
from datetime import date
import json
from uuid import UUID, uuid4
import pytest


def _clients(tmp_path, monkeypatch):
    monkeypatch.setenv("PPA_DATA", str(tmp_path))
    monkeypatch.setenv("PPA_DEMO", "1")
    import server
    from backend import chatbot, core

    # Keep demo requests independent of the developer's real .env and provider keys.
    monkeypatch.setattr(chatbot, "ROOT", tmp_path)
    for name in ("PPA_ENV_FILE", "PPA_CHATBOT_PROVIDER", "PPA_OLLAMA_MODEL", "MODEL_API_KEY",
                 "PPA_MUSE_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "PPA_GEMINI_API_KEY",
                 "OPENAI_API_KEY", "PPA_OPENAI_API_KEY", "SERPAPI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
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


def test_shoot_category_quick_actions_use_matching_or_eligible_studios(tmp_path, monkeypatch):
    from collections import defaultdict, deque

    brand = _clients(tmp_path, monkeypatch)(9)
    from backend import chatbot, core

    def unexpected_call(*args, **kwargs):
        pytest.fail("Category cards should not call an external provider")

    monkeypatch.setattr(chatbot, "_ask_llm", unexpected_call)
    monkeypatch.setattr(chatbot, "_pinterest_references", unexpected_call)
    monkeypatch.setattr(chatbot, "_rate_hits", defaultdict(deque))
    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE role='studio'")
        for sid, name, profile in (
            (901, "가상 가방 스튜디오", {"category": "가방", "cover": "/photos/samples/A03_05_campaign.webp", "price": 20000}),
            (902, "가상 의류 스튜디오", {"categories": ["상의"], "cover": "/photos/samples/W03_01_main.webp", "price": 1}),
            (903, "QA 아웃도어 스튜디오", {"categories": ["아웃도어 MEN"], "cover": "/photos/samples/O02_01_main.webp", "price": 1}),
            (904, "심사 중인 아웃도어 스튜디오", {"categories": ["아웃도어 WOMEN"], "cover": "/photos/samples/O02_01_main.webp", "price": 1}),
        ):
            db.execute("INSERT INTO users(id,name,role,profile) VALUES(?,?,'studio',?)",
                       (sid, name, core.encode(profile)))
        db.execute("UPDATE users SET is_qa=1 WHERE id=903")
        db.execute("UPDATE users SET review_status='pending' WHERE id=904")

    response = brand.post("/api/chatbot", json={
        "quickAction": "studio", "category": "잡화 (ACC)", "message": "잡화 (ACC) 촬영 스튜디오 추천해줘",
    })
    assert response.status_code == 200
    assert response.json()["actions"] == [
        {"label": "가상 가방 스튜디오에 견적 문의하기", "studioId": 901},
        {"label": "잡화 (ACC) 스튜디오 찾기", "page": "explore", "category": "잡화 (ACC)"},
    ]

    outdoor_question = {
        "quickAction": "studio", "category": "아웃도어", "message": "아웃도어 촬영 스튜디오 추천해줘",
    }
    response = brand.post("/api/chatbot", json=outdoor_question)
    assert response.status_code == 200
    # 그 분야를 찍는 테스트 스튜디오를 포트폴리오로 안내하고, 다른 분야의 스튜디오는 섞지 않는다.
    assert "추천 스튜디오" in response.json()["answer"]
    assert response.json()["actions"] == [
        {"label": "QA 아웃도어 스튜디오 포트폴리오 보기", "studioId": 903, "view": True},
        {"label": "아웃도어 스튜디오 찾기", "page": "explore", "category": "아웃도어"},
    ]

    typed = brand.post("/api/chatbot", json={"message": outdoor_question["message"]})
    assert typed.status_code == 200
    assert typed.json() == response.json()

    # 그 분야의 테스트 스튜디오도 없으면 다른 분야의 일반 스튜디오만 안내한다.
    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE id=903")
    response = brand.post("/api/chatbot", json=outdoor_question)
    assert "등록된 스튜디오는 아직 없어요" in response.json()["answer"]
    assert response.json()["actions"] == [
        {"label": "가상 의류 스튜디오에 견적 문의하기", "studioId": 902},
        {"label": "가상 가방 스튜디오에 견적 문의하기", "studioId": 901},
        {"label": "전체 스튜디오 보기", "page": "explore"},
    ]
    with core.transaction() as db:
        db.execute("UPDATE users SET active=1 WHERE id=903")

    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE id IN (901, 902)")
    response = brand.post("/api/chatbot", json=outdoor_question)
    assert response.status_code == 200
    assert "테스트 스튜디오" in response.json()["answer"]
    assert response.json()["actions"] == [
        {"label": "QA 아웃도어 스튜디오 포트폴리오 보기", "studioId": 903, "view": True},
        {"label": "아웃도어 스튜디오 찾기", "page": "explore", "category": "아웃도어"},
    ]

    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE id=903")
    response = brand.post("/api/chatbot", json=outdoor_question)
    assert "공개 스튜디오가 없어요" in response.json()["answer"]
    assert response.json()["actions"] == [
        {"label": "전체 스튜디오 보기", "page": "explore"},
    ]

    with core.transaction() as db:
        db.execute("UPDATE users SET active=1 WHERE id=903")
        db.execute("UPDATE users SET is_qa=1 WHERE id=9")
    response = brand.post("/api/chatbot", json=outdoor_question)
    assert response.status_code == 200
    assert response.json()["actions"] == [
        {"label": "QA 아웃도어 스튜디오에 견적 문의하기", "studioId": 903},
        {"label": "아웃도어 스튜디오 찾기", "page": "explore", "category": "아웃도어"},
    ]

    response = brand.post("/api/chatbot", json={
        "quickAction": "reference", "category": "아웃도어", "message": "아웃도어 촬영 레퍼런스 찾아줘",
    })
    assert response.status_code == 200
    assert response.json()["actions"][0]["category"] == "아웃도어"
    assert response.json()["actions"][0]["url"].startswith("https://kr.pinterest.com/search/pins/?q=")
    assert response.json()["references"][0]["image"] == "/photos/samples/O02_01_main.webp"

    for category in ("임의 분류", "키즈"):
        response = brand.post("/api/chatbot", json={
            "quickAction": "studio", "category": category, "message": "아웃도어 촬영 스튜디오 추천해줘",
        })
        assert response.status_code == 400


def test_test_studios_are_recommended_together_but_view_only(tmp_path, monkeypatch):
    """일반 계정은 테스트 스튜디오에 의뢰할 수 없으므로 의뢰 버튼 없이 포트폴리오만 보여 준다."""
    from collections import defaultdict, deque

    brand = _clients(tmp_path, monkeypatch)(9)
    from backend import chatbot, core

    prompts = []
    monkeypatch.setattr(chatbot, "_rate_hits", defaultdict(deque))
    monkeypatch.setattr(chatbot, "_provider_key", lambda: "test")
    monkeypatch.setattr(chatbot, "_ask_llm",
                        lambda instructions, *_: prompts.append(instructions) or "답변이에요.")
    question = {"message": "가방 촬영 잘하는 스튜디오 추천해줘"}

    def studio_actions(body=question):
        response = brand.post("/api/chatbot", json=body)
        assert response.status_code == 200
        return [a for a in response.json()["actions"] if "studioId" in a]

    # 실제 스튜디오를 먼저 놓고 남는 자리에 같은 분야의 테스트 스튜디오를 넣는다.
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1 WHERE role='studio' AND id<>127")
    first, *rest = studio_actions()
    assert first == {"label": "토트 필름에 견적 문의하기", "studioId": 127}
    assert len(rest) == 2 and all(a["view"] is True for a in rest)
    # 물어본 분야를 찍지 않는 실제 스튜디오는 섞지 않는다.
    with core.transaction() as db:
        kinds = {row["id"]: core.decode(row["profile"])["category"]
                 for row in db.execute("SELECT id,profile FROM users WHERE role='studio'")}
    for message, kind in (("의류 촬영 스튜디오 추천해줘", "의류"),
                          ("원피스 예쁘게 찍는 스튜디오 추천해줘", "의류 WOMEN"),
                          ("키즈 촬영 스튜디오 추천해줘", "키즈")):
        tests = studio_actions({"message": message})
        assert len(tests) == 3
        assert all(a["view"] is True and kinds[a["studioId"]].startswith(kind) for a in tests)
    # 분야를 말하지 않아도 테스트 스튜디오를 함께 추천한다.
    first, *rest = studio_actions({"message": "스튜디오 추천해줘"})
    assert first["studioId"] == 127 and "view" not in first
    assert len(rest) == 2 and all(a["view"] is True for a in rest)
    # 실제 촬영을 하지 않는 견적 연습용 스튜디오는 맨 아래에 놓는다.
    with core.transaction() as db:
        name = db.execute("SELECT name FROM users WHERE id=127").fetchone()["name"]
        db.execute("UPDATE users SET name='빠던 테스트 스튜디오 · 실제 촬영 불가' WHERE id=127")
    *others, last = studio_actions({"message": "스튜디오 추천해줘"})
    assert len(others) == 2 and all(a["view"] is True for a in others)
    assert last == {"label": "빠던 테스트 스튜디오 · 실제 촬영 불가에 견적 문의하기", "studioId": 127}
    with core.transaction() as db:
        db.execute("UPDATE users SET name=? WHERE id=127", (name,))
    # 실제 스튜디오로 세 자리가 차면 테스트 스튜디오는 추천에도, AI가 읽는 목록에도 넣지 않는다.
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=0 WHERE role='studio' AND profile LIKE '%잡화%'")
    assert all("view" not in a for a in studio_actions())
    assert '"testOnly"' not in prompts[-1]

    # 운영 사이트처럼 테스트 스튜디오만 있는 경우
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1 WHERE role='studio'")
    shown = studio_actions()
    assert len(shown) == 3
    assert all(a["view"] is True and a["label"].endswith(" 포트폴리오 보기") for a in shown)
    with core.transaction() as db:
        for action in shown:
            row = db.execute("SELECT profile FROM users WHERE id=?", (action["studioId"],)).fetchone()
            assert core.decode(row["profile"])["category"].startswith("잡화")
    assert '"testOnly": true' in prompts[-1]
    quick = brand.post("/api/chatbot", json={
        "quickAction": "studio", "message": "패션 의류 촬영 스튜디오 추천해줘"}).json()
    assert "테스트 스튜디오" in quick["answer"] and "견적을 문의하세요" not in quick["answer"]

    # 테스트 브랜드는 테스트 스튜디오에 의뢰할 수 있다.
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1 WHERE id=9")
    own = studio_actions()
    assert [a["studioId"] for a in own] == [a["studioId"] for a in shown]
    assert all("view" not in a and a["label"].endswith("에 견적 문의하기") for a in own)
    # 실제 스튜디오만 있으면 테스트 브랜드에는 추천하지 않는다.
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=0 WHERE role='studio'")
    assert studio_actions() == []


@pytest.mark.parametrize("committed", [False, True])
def test_save_retry_reuses_model_answer(tmp_path, monkeypatch, caplog, committed):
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
    caplog.set_level("INFO", logger=chatbot.logger.name)
    payload = {"message": "저장 재시도 검증", "requestId": str(uuid4())}
    for _ in range(2):
        response = client.post("/api/chatbot", json=payload)
        assert response.status_code == 200
        assert response.json()["turnId"] == 1
        assert response.headers["x-request-id"] == payload["requestId"]
    assert len(calls) == len(rows) == 1
    events = [json.loads(record.getMessage()) for record in caplog.records if record.name == chatbot.logger.name]
    assert all(event["request_id"] == payload["requestId"] for event in events)
    assert any(event["event"] == "chatbot_db_attempt_failed" and event["stage"] == "history_commit"
               and event["will_retry"] for event in events)
    assert any(event["stage"] == "history_reused" and event["status"] == 200 for event in events)
    for private_text in (payload["message"], "검증용 답변", "simulated connection loss"):
        assert private_text not in caplog.text


def test_unexpected_chat_error_has_safe_log_and_generated_id(tmp_path, monkeypatch, caplog):
    client = _clients(tmp_path, monkeypatch)(9)
    from backend import chatbot

    private_value = "mock provider error with private credentials"

    def fail(*args):
        raise RuntimeError(private_value)

    monkeypatch.setattr(chatbot, "_history_enabled", lambda: False)
    monkeypatch.setattr(chatbot, "_ask_llm", fail)
    response = client.post("/api/chatbot", json={"message": "private synthetic question"})
    assert response.status_code == 500
    request_id = str(UUID(response.headers["x-request-id"]))
    events = [json.loads(record.getMessage()) for record in caplog.records if record.name == chatbot.logger.name]
    assert events == [{
        "event": "chatbot_request", "request_id": request_id, "stage": "answer_generate",
        "status": 500, "error_type": "RuntimeError",
    }]
    assert private_value not in caplog.text + response.text
    assert "private synthetic question" not in caplog.text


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
        "budget": "500000",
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


@pytest.mark.parametrize(
    ("status", "label", "kind"),
    [
        ("샘플 검토", "테스트 촬영본 검수로 이동", "sample_review"),
        ("납품 검수", "납품 검수로 이동", "delivery_review"),
        ("완료", "승인본 ZIP 받으러 가기", "approved_zip"),
        ("수정 요청", "프로젝트 상태 보기", "project_status"),
        (None, "스튜디오 찾아보기", None),
    ],
)
def test_project_quick_question_has_one_current_action(tmp_path, monkeypatch, status, label, kind):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot, core

    monkeypatch.setattr(chatbot, "_ask_llm", lambda *_: pytest.fail("추천 질문에서 모델을 호출했습니다."))
    brand = client(9)
    with core.transaction() as db:
        db.execute("INSERT INTO users(id,name,role) SELECT 20,name,'brand' FROM users WHERE id=9")
        if status:
            doc = {
                "title": "내 가상 의뢰", "status": status, "cuts": ["정면"],
                "samples": [{"photo": "/api/photo/" + "1" * 36 + ".png"}],
                "files": [[{
                    "result": "승인" if status == "완료" else "대기",
                    "photo": "/api/photo/" + "2" * 36 + ".png",
                }]],
            }
            db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(1,9,1,?)", (core.encode(doc),))
            if status in ("샘플 검토", "납품 검수"):
                db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(2,9,1,?)", (
                    core.encode({"title": "최근 처리 대기 의뢰", "status": "본 촬영"}),
                ))
        db.execute(
            "INSERT INTO jobs(id,brand,studio,doc) VALUES(21,20,1,?)",
            (core.encode({"title": "동명 브랜드의 별도 의뢰", "status": "견적 검토"}),),
        )

    result = brand.post("/api/chatbot", json={
        "quickAction": "project", "message": chatbot.QUICK_QUESTIONS["project"],
    })
    assert result.status_code == 200
    assert "동명 브랜드의 별도 의뢰" not in result.text
    action, = result.json()["actions"]
    if status is None:
        assert action == {"label": label, "page": "explore"}
        assert "촬영 의뢰가 없" in result.json()["answer"]
    else:
        assert action == {"label": label, "page": "brand", "jobId": 1, "projectAction": kind}
        assert ("테스트 촬영본 검수" if status == "샘플 검토" else status) in result.json()["answer"]
    if status == "수정 요청":
        assert "스튜디오" in result.json()["answer"]


def test_project_action_is_rechecked_after_status_and_access_change(tmp_path, monkeypatch):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot, core

    monkeypatch.setattr(chatbot, "_ask_llm", lambda *_: pytest.fail("프로젝트 버튼 확인에서 모델을 호출했습니다."))
    brand = client(9)
    endpoint = "/api/chatbot/projects/1/action"
    with core.transaction() as db:
        db.execute(
            "INSERT INTO jobs(id,brand,studio,doc) VALUES(1,9,1,?)",
            (core.encode({"title": "샘플 의뢰", "status": "샘플 검토",
                          "samples": [{"photo": "/api/photo/" + "1" * 36 + ".png"}]}),),
        )
    assert brand.get(endpoint).json()["actions"][0]["projectAction"] == "sample_review"
    with core.transaction() as db:
        db.execute("UPDATE jobs SET doc=? WHERE id=1", (
            core.encode({"title": "샘플 의뢰", "status": "본 촬영"}),
        ))
    current = brand.get(endpoint)
    assert current.status_code == 200
    assert current.json()["actions"][0]["projectAction"] == "project_status"
    with core.transaction() as db:
        db.execute("UPDATE jobs SET brand=20 WHERE id=1")
    assert brand.get(endpoint).status_code == 404
    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE id=9")
    assert brand.get(endpoint).status_code == 403
    denied = brand.post("/api/chatbot", json={
        "quickAction": "project", "message": chatbot.QUICK_QUESTIONS["project"],
    })
    assert denied.status_code == 403 and "actions" not in denied.json()


def test_project_quick_replay_recomputes_action_for_the_same_turn(tmp_path, monkeypatch):
    brand = _clients(tmp_path, monkeypatch)(9)
    from backend import chatbot, core

    monkeypatch.setattr(chatbot, "_ask_llm", lambda *_: pytest.fail("추천 질문 재시도에서 모델을 호출했습니다."))
    monkeypatch.setattr(chatbot, "_history_enabled", lambda: True)
    message = chatbot.QUICK_QUESTIONS["project"]
    with core.transaction() as db:
        db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(1,9,1,?)", (
            core.encode({"title": "검수 완료 의뢰", "status": "완료", "cuts": ["정면"],
                         "files": [[{"result": "승인", "photo": "/api/photo/" + "2" * 36 + ".png"}]]}),
        ))

    class History:
        def execute(self, statement, params=()):
            assert "INSERT INTO chat_turns" not in statement
            return self

        def fetchone(self):
            return {
                "id": 41, "question": message, "deleted_at": None,
                "response": {"answer": "이전 샘플 검수", "actions": [
                    {"label": "샘플 검수로 이동", "page": "brand", "jobId": 1, "projectAction": "sample_review"},
                ]},
            }

    @contextmanager
    def history():
        yield History()

    monkeypatch.setattr(chatbot, "_history_transaction", history)
    replay = brand.post("/api/chatbot", json={"quickAction": "project", "message": message, "requestId": str(uuid4())})
    assert replay.status_code == 200
    assert replay.json()["turnId"] == 41
    assert replay.json()["actions"][0]["projectAction"] == "approved_zip"
    assert "이전 샘플 검수" not in replay.json()["answer"]


def test_history_delete_retry_returns_success_only_for_owner(tmp_path, monkeypatch):
    import hashlib
    import sqlite3
    import time
    from contextlib import closing

    psycopg = pytest.importorskip("psycopg")
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot, core

    brand, other = client(9), client()
    token = "synthetic-other-brand-history"
    with core.transaction() as db:
        db.execute("INSERT INTO users(id,name,role) SELECT 20,name,'brand' FROM users WHERE id=9")
        db.execute(
            "INSERT INTO sessions(token,uid,expires) VALUES(?,20,?)",
            (hashlib.sha256(token.encode()).hexdigest(), time.time() + 600),
        )
    other.cookies.set(core.COOKIE, token)

    @contextmanager
    def history():
        with closing(sqlite3.connect(tmp_path / "history.sqlite")) as db, db:
            db.row_factory = sqlite3.Row
            db.create_function("now", 0, time.time)
            yield db
        if fail_after_commit:
            raise psycopg.OperationalError("synthetic disconnect after delete commit")

    fail_after_commit = False
    with history() as db:
        db.execute("""CREATE TABLE chat_turns (
            id INTEGER PRIMARY KEY, brand_id INTEGER, question TEXT, response TEXT,
            created TEXT, deleted_at REAL, request_id TEXT)""")
        db.executemany(
            "INSERT INTO chat_turns VALUES(?,?,?,?,?,NULL,NULL)",
            [(1, 9, "지울 대화", "답변", "now"), (2, 9, "남길 대화", "답변", "now"),
             (3, 20, "다른 계정", "답변", "now")],
        )
    monkeypatch.setattr(chatbot, "_history_enabled", lambda: True)
    monkeypatch.setattr(chatbot, "_history_transaction", history)
    history_url = "/api/chatbot/history"
    delete_url = history_url + "/delete"

    def visible(account):
        response = account.get(history_url)
        assert response.status_code == 200
        return [row["id"] for row in response.json()["turns"]]

    assert visible(brand) == [1, 2]
    assert visible(other) == [3]
    assert other.post(delete_url, json={"id": 1}).status_code == 404
    fail_after_commit = True
    result_lost = brand.post(delete_url, json={"id": 1})
    fail_after_commit = False
    assert result_lost.status_code == 503
    assert visible(brand) == [2]
    with history() as db:
        first_delete = db.execute("SELECT question,response,deleted_at FROM chat_turns WHERE id=1").fetchone()
        assert first_delete["question"] is None and first_delete["response"] is None
        assert first_delete["deleted_at"] is not None
    replay = brand.post(delete_url, json={"id": 1})
    assert replay.status_code == 200 and replay.json() == {"ok": True}
    assert other.post(delete_url, json={"id": 1}).status_code == 404
    assert brand.post(delete_url, json={"id": 999}).status_code == 404
    with history() as db:
        assert db.execute("SELECT question,response,deleted_at FROM chat_turns WHERE id=1").fetchone() == first_delete
    assert visible(brand) == [2]
    assert visible(other) == [3]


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
        action.get("url", "").startswith("https://www.google.com/search?tbm=isch&q=") and "site%3Apinterest" not in action["url"]
        for action in reference.json()["actions"]
    )
    assert reference.json()["references"] == []

    studio = brand.post(
        "/api/chatbot",
        json={"message": "원피스 스튜디오 추천하고 견적 문의 연결해줘"},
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


@pytest.mark.parametrize("retry_succeeds", [True, False])
def test_pinterest_timeout_retries_once_before_google(monkeypatch, retry_succeeds):
    from backend import chatbot

    monkeypatch.setenv("SERPAPI_API_KEY", "test-key")
    calls = []

    def search(url, *, params, timeout):
        calls.append(params["q"])
        assert timeout > 0
        if len(calls) == 1 or (len(calls) == 3 and not retry_succeeds):
            raise chatbot.httpx.ReadTimeout("slow image search")
        items = []
        if len(calls) == 3:
            items.append({"title": "Cotton trousers", "link": "https://www.pinterest.com/pin/42/",
                          "original": "https://i.pinimg.com/test.jpg"})
        return chatbot.httpx.Response(200, json={"images_results": items},
                                      request=chatbot.httpx.Request("GET", url))

    monkeypatch.setattr(chatbot.httpx, "get", search)
    cards = chatbot._pinterest_references("바지")
    assert calls[0] == calls[2] != calls[1]
    if retry_succeeds:
        assert len(calls) == 3 and cards[0]["link"].endswith("/pin/42/")
    else:
        assert len(calls) == 4 and "-site:pinterest.com" in calls[-1]
        assert cards == []


def test_pinterest_references_fetch_images(monkeypatch):
    from backend import chatbot

    monkeypatch.setenv("SERPAPI_API_KEY", "test-key")
    calls = []
    payload = {"images_results": [
        {"title": "Sneakers for casual pants", "link": "https://www.pinterest.com/pin/8/",
         "original": "https://i.pinimg.com/shoes.jpg"},
        {"title": "Tailored pants", "link": "https://kr.pinterest.com/pin/1/",
         "original": "https://i.pinimg.com/a.jpg"},
        {"title": "Pants editorial", "link": "https://pinterest.com.evil.com/pin/2/",
         "original": "https://i.pinimg.com/b.jpg"},
        {"title": "Cotton trousers", "link": "https://www.pinterest.com/pin/3/",
         "thumbnail": "https://serpapi.com/searches/c.png"},
        {"title": "Tailored pants", "link": "https://www.pinterest.com/pin/1/",
         "original": "https://i.pinimg.com/duplicate.jpg"},
    ]}

    def fake_get(url, **kwargs):
        calls.append(kwargs["params"])
        return chatbot.httpx.Response(
            200, json=payload if len(calls) == 2 else {"images_results": payload["images_results"][:1]},
            request=chatbot.httpx.Request("GET", url),
        )

    monkeypatch.setattr(chatbot.httpx, "get", fake_get)
    query = chatbot._reference_query("따듯한 무드의 바지 래퍼런스 찾아줘 site:example.com")
    refs = chatbot._pinterest_references(query)
    assert all(call["engine"] == "google_images" for call in calls)
    assert [call["q"] for call in calls] == [
        "site:pinterest.com trousers product flat lay", "site:pinterest.com pants product photography",
    ]
    assert [r["link"] for r in refs] == [
        "https://www.pinterest.com/pin/1/", "https://www.pinterest.com/pin/3/",
    ]
    assert [r["image"] for r in refs] == [
        "https://i.pinimg.com/a.jpg", "https://serpapi.com/searches/c.png",
    ]


@pytest.mark.parametrize(("query", "primary", "secondary", "title", "unrelated"), [
    ("아이보리 니트 레이어드 의류 촬영", "ivory knit sweater layered outfit", "ivory knitwear",
     "Ivory cable knit sweater", "Red cotton tank top"),
    ("미니멀한 검정 가죽 가방 잡화 촬영", "minimal black leather bag", "black leather handbag",
     "Black leather tote bag", "Pink canvas shopper bag"),
    ("베이지 심리스 브라 이너웨어 제품 촬영", "beige seamless bra", "beige seamless bralette",
     "Beige seamless bra", "Black seamless bra"),
])
def test_apparel_search_keeps_requested_attributes(query, primary, secondary, title, unrelated):
    from backend.reference_search import search_plan

    plan = search_plan(query)
    assert plan.terms == (primary, secondary)
    assert plan.relevance(title)[0] == len(plan.attributes)
    assert plan.relevance(unrelated) is None


@pytest.mark.parametrize(("message", "query", "title"), [
    ("따듯한 무드의 바지 래퍼런스 찾아줘", "trousers product flat lay", "Linen trousers"),
    ("에펠탑에서 차가운 느낌", "Eiffel Tower Paris cool tones street photography", "Eiffel Tower at blue hour"),
    ("에펠탑 배경의 재킷 느낌 래퍼런스", "Eiffel Tower Paris jacket fashion editorial", "Jacket outfit at the Eiffel Tower"),
])
def test_pinterest_search_for_a_regular_brand_account(tmp_path, monkeypatch, message, query, title):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot

    brand = client()
    joined = brand.post("/api/auth", json={
        "mode": "join", "role": "brand", "agree": True, "name": "일반 브랜드",
        "email": "regular-brand@example.test", "password": "test-only-passphrase",
    })
    assert joined.status_code == 200
    assert not joined.json().get("isQA")
    monkeypatch.setenv("SERPAPI_API_KEY", "qa-test-key")

    def no_model(*args):
        pytest.fail("An ordinary brand must be able to search without an AI model")

    def google_images(url, *, params, timeout):
        assert params["q"] == f"site:pinterest.com {query}"
        return chatbot.httpx.Response(200, request=chatbot.httpx.Request("GET", url), json={
            "images_results": [{
                "title": title,
                "link": "https://www.pinterest.com/pin/reference-photo--42/",
                "original": "https://i.pinimg.com/reference.jpg",
            }],
        })

    monkeypatch.setattr(chatbot, "_ask_llm", no_model)
    monkeypatch.setattr(chatbot.httpx, "get", google_images)
    request = {"message": message}
    result = brand.post("/api/chatbot", json=request)
    assert result.status_code == 200
    assert [ref["link"] for ref in result.json()["references"]] == ["https://www.pinterest.com/pin/42/"]
    assert client().post("/api/chatbot", json=request).status_code == 403


@pytest.mark.parametrize("question", ["와일드한 분위기", "웜톤 무드 알려줘"])
def test_mood_only_empty_results_show_search_link(tmp_path, monkeypatch, question):
    from backend import chatbot

    brand = _clients(tmp_path, monkeypatch)(9)
    monkeypatch.setattr(chatbot, "_ask_llm", lambda *args: pytest.fail("Unexpected model request"))
    monkeypatch.setattr(chatbot, "_pinterest_references", lambda query: [])
    response = brand.post("/api/chatbot", json={"message": question})
    assert response.status_code == 200
    assert response.json()["references"] == []
    assert "표시할 사진이 없어요" in response.json()["answer"]
    assert response.json()["actions"][0]["url"].startswith("https://www.google.com/search?")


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


@pytest.mark.parametrize("provider", ["openai", "gemini", "muse", "ollama"])
def test_model_timeout_does_not_retry_or_block_quick_tools(tmp_path, monkeypatch, provider):
    brand = _clients(tmp_path, monkeypatch)(9)
    from collections import defaultdict, deque
    from backend import chatbot

    monkeypatch.setattr(chatbot, "_rate_hits", defaultdict(deque))
    monkeypatch.setattr(chatbot, "_provider", lambda: provider)
    for name in ("_api_key", "_gemini_api_key", "_muse_api_key"):
        monkeypatch.setattr(chatbot, name, lambda: "mock-key")
    monkeypatch.setenv("PPA_OLLAMA_MODEL", "mock-model")
    calls = []

    def timeout(*args, **kwargs):
        calls.append(1)
        raise chatbot.httpx.ReadTimeout("synthetic timeout")

    monkeypatch.setattr(chatbot.httpx, "post", timeout)
    failed = brand.post("/api/chatbot", json={"message": "모의 모델 시간 초과"})
    assert failed.status_code == 504
    assert "시간이 초과" in failed.json()["detail"]
    for topic in ("project", "support"):
        response = brand.post("/api/chatbot", json={
            "quickAction": topic, "message": chatbot.QUICK_QUESTIONS[topic],
        })
        assert response.status_code == 200
        assert response.json()["actions"]
    support = brand.post("/api/chatbot/support", json={
        "email": "mock@example.test", "message": "모델 시간 초과 후 문의 접수", "requestId": str(uuid4()),
    })
    assert support.status_code == 200
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("provider", "payload"),
    [
        ("openai", {"output": 1}),
        ("muse", []),
        ("gemini", {"candidates": [{"content": 1}]}),
        ("ollama", {"message": {"content": 1}}),
    ],
)
def test_invalid_provider_response_returns_recoverable_error(tmp_path, monkeypatch, provider, payload):
    import httpx
    from collections import defaultdict, deque

    brand = _clients(tmp_path, monkeypatch)(9)
    from backend import chatbot

    monkeypatch.setattr(chatbot, "_rate_hits", defaultdict(deque))
    monkeypatch.setattr(chatbot, "_provider", lambda: provider)
    for name in ("_api_key", "_gemini_api_key", "_muse_api_key"):
        monkeypatch.setattr(chatbot, name, lambda: "mock-key")
    monkeypatch.setenv("PPA_OLLAMA_MODEL", "mock-model")
    calls = []

    def malformed(url, **kwargs):
        calls.append(1)
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(chatbot.httpx, "post", malformed)
    response = brand.post("/api/chatbot", json={"message": "모의 잘못된 모델 응답"})
    assert response.status_code == 502
    assert "다시 시도" in response.json()["detail"]
    assert len(calls) == 2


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


def test_cut_type_questions_recommend_studios_with_confirmed_photos(tmp_path, monkeypatch):
    client = _clients(tmp_path, monkeypatch)
    from backend import chatbot

    rows = client(9).get("/api/state").json()["studios"]
    studios = [chatbot._studio_summary(row) for row in rows]
    shots = {row["id"]: row["workShots"] for row in rows}

    def recommended(message):
        return [a for a in chatbot._actions(message, [], studios) if "studioId" in a]

    for message, cut in (
        ("옷걸이컷 잘하는 스튜디오 추천해줘", "옷걸이컷"),
        ("키즈 탑 촬영 스튜디오 추천해줘", "바닥컷"),
        ("행거 컷 찍어 주는 곳 있어?", "옷걸이컷"),
    ):
        actions = recommended(message)
        assert actions and all(a["cut"] == cut for a in actions)
        assert all(cut in shots[a["studioId"]] for a in actions)
    # 고스트컷 사진이 없는 스튜디오는 고스트컷 질문에 추천하지 않는다.
    for a in recommended("고스트컷 스튜디오 추천해줘"):
        assert a["cut"] == "고스트컷" and "고스트컷" in shots[a["studioId"]]
