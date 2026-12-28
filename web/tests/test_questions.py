from test_policy import env  # noqa: F401


def test_saved_count(env):  # noqa: F811
    _, client = env
    count = lambda: next(  # noqa: E731
        s["savedCount"]
        for s in client().get("/api/state").json()["studios"]
        if s["id"] == 1
    )
    before, brand = count(), client(9)
    for saved, expected in ((True, 1), (True, 1), (False, 0)):
        body = {"id": 1, "saved": saved}
        assert brand.post("/api/bookmark", json=body).status_code == 200
        assert count() == before + expected


def test_questions_privacy_and_answers(env):  # noqa: F811
    _, client = env
    guest, brand, owner, other = client(), client(9), client(1), client(2)
    body = {"studio": 1, "body": "비밀 일정 문의", "private": True}
    assert guest.post("/api/question", json=body).status_code == 403
    assert owner.post("/api/question", json=body).status_code == 403
    for bad in ({"body": " "}, {"private": "yes"}, {"studio": 9}, {"body": "가" * 501}):
        assert brand.post("/api/question", json={**body, **bad}).status_code == 400
    assert brand.post("/api/question", json=body).status_code == 200

    first = lambda c: c.get("/api/studios/1").json()["questions"][0]  # noqa: E731
    assert first(guest)["body"] is None and first(other)["body"] is None
    assert "비밀 일정" not in guest.get("/api/studios/1").text
    assert first(brand)["body"] == first(owner)["body"] == body["body"]
    reply = {"id": first(owner)["id"], "body": "가능합니다."}
    assert other.post("/api/answer", json=reply).status_code == 400
    assert brand.post("/api/answer", json=reply).status_code == 403
    assert owner.post("/api/answer", json=reply).status_code == 200
    assert owner.post("/api/answer", json=reply).status_code == 400
    assert first(brand)["answer"] == "가능합니다."
    assert first(guest)["answer"] is None and first(guest)["answered"]
    for _ in range(5):
        assert brand.post("/api/question", json=body).status_code == 200
    assert brand.post("/api/question", json=body).status_code == 400
    assert guest.get("/api/studios/9").status_code == 404
