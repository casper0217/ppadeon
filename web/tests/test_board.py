from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from uuid import uuid4

import test_policy

env = test_policy.env


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


def brief():
    return {
        "requestId": uuid4().hex,
        "title": "신상품 가방",
        "kind": "연출컷",
        "budget": 700000,
        "deadline": day(3),
        "sample": day(6),
        "due": day(11),
        "criteria": "흰 배경과 자연광",
        "products": [{"name": "캔버스백", "views": [{"label": "정면", "count": 2}]}],
    }


def bid(price=650000):
    return {"budget": price, "sample": day(5), "due": day(10), "scope": "보정 포함"}


def test_edit_and_replace_require_current_versions(env):
    _, client = env
    owner, studio, other = client(9), client(1), client(2)
    data = brief()
    post = owner.post("/api/board", json=data).json()
    path = f"/api/board/{post}"
    changed = dict(data, revision=0, title="변경된 의뢰")
    assert studio.post(path + "/edit", json=changed).status_code == 403
    assert owner.post(path + "/edit", json=changed).is_success
    assert owner.post(path + "/edit", json=changed).status_code == 409
    assert studio.post(path + "/apply", json=bid()).status_code == 409
    old = studio.post(path + "/apply", json=dict(bid(), revision=1)).json()
    assert owner.post(path + "/edit", json=dict(changed, revision=1)).status_code == 409
    proposal = dict(bid(500000), revision=1, replace=old)
    assert other.post(path + "/apply", json=proposal).status_code == 409
    new = studio.post(path + "/apply", json=proposal).json()
    assert old != new
    assert studio.post(path + "/apply", json=proposal).status_code == 409
    assert owner.post(path + "/select", json={"bid": old}).status_code == 409
    assert owner.post(path + "/select", json={"bid": new}).is_success


def test_visibility_and_ownership(env):
    core, client = env
    brand, a, b, guest = client(9), client(1), client(2), client()
    other = client(3)
    with core.transaction() as db:
        db.execute("UPDATE users SET role='brand' WHERE id=3")
    data = brief()
    for c in (guest, a, client(10)):
        assert c.post("/api/board", json=data).status_code == 403
    post = brand.post("/api/board", json=data).json()
    assert brand.post("/api/board", json=data).json() == post
    assert brand.post("/api/board", json=dict(data, title="변경")).status_code == 409
    path = f"/api/board/{post}"
    public = guest.get("/api/board?post=1").json()["items"][0]
    assert (
        not {"products", "criteria", "offers", "mine", "brand", "count"} & public.keys()
    )
    assert guest.post(path + "/apply", json=bid()).status_code == 403
    assert guest.get("/api/board?view=mine").status_code == 403
    assert other.get("/api/board?view=mine&post=1").status_code == 404
    assert a.get("/api/board?view=mine").status_code == 403
    aid = a.post(path + "/apply", json=bid()).json()
    assert a.post(path + "/apply", json=bid()).status_code == 409
    assert b.post(path + "/withdraw", json={"bid": aid}).status_code == 403
    assert a.post(path + "/withdraw", json={"bid": aid}).is_success
    assert a.get("/api/board?view=applied").json()["items"] == []
    assert brand.post(path + "/select", json={"bid": aid}).status_code == 409
    aid = a.post(path + "/apply", json=bid()).json()
    b.post(path + "/apply", json=bid(600000)).raise_for_status()
    assert "650000" not in b.get("/api/board?post=1").text
    assert (
        len(brand.get("/api/board?view=mine&post=1").json()["items"][0]["offers"]) == 2
    )
    assert brand.get("/api/board?view=mine").json()["items"][0]["count"] == 2
    with core.transaction() as db:
        db.execute("UPDATE users SET review_status='pending' WHERE id=1")
    prior = a.get("/api/board?view=applied&post=1").json()["items"][0]
    assert "mine" in prior and "criteria" not in prior
    assert brand.post(path + "/select", json={"bid": aid}).status_code == 400
    for action in ("cancel", "select"):
        assert other.post(path + "/" + action, json={"bid": aid}).status_code == 403
    assert not brand.get("/api/state").json()["jobs"]
    assert brand.post(path + "/cancel", json={}).is_success
    assert brand.post(path + "/select", json={"bid": aid}).status_code == 409
    assert not guest.get("/api/board").json()["items"]


def test_single_winner_and_private_chat(env):
    _, client = env
    brand, a, b = client(9), client(1), client(2)
    post = brand.post("/api/board", json=brief()).json()
    path = f"/api/board/{post}"
    bids = [c.post(path + "/apply", json=bid()).json() for c in (a, b)]

    def choose(key):
        return brand.post(path + "/select", json={"bid": key})

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(choose, bids))
    assert sorted(r.status_code for r in responses) == [200, 409]
    i = next(i for i, r in enumerate(responses) if r.is_success)
    selected, declined = (a, b) if i == 0 else (b, a)
    job = responses[i].json()
    assert choose(bids[i]).json() == job
    result = brand.get(f"/api/board?view=mine&post={post}").json()["items"][0]
    assert result["chosenStudio"] == i + 1
    assert selected.post(path + "/withdraw", json={"bid": bids[i]}).status_code == 409
    assert brand.post(path + "/cancel", json={}).status_code == 409
    assert len(brand.get("/api/state").json()["jobs"]) == 1
    doc = selected.get("/api/state").json()["jobs"][0]
    assert doc["id"] == job and doc["status"] == "견적 요청" and not doc["quotes"]
    assert len(doc["cutDetails"]) == 2 and doc["selectedBid"]["budget"] == 650000
    assert doc["events"][0]["note"] == "공개프로젝트에서 작업자를 선정했습니다."
    assert declined.get("/api/state").json()["jobs"] == []
    lost = declined.get("/api/board?view=applied").json()["items"][0]
    assert lost["status"] == "미선정" and "job" not in lost
    chat = f"/api/jobs/{job}/messages?account="
    assert brand.post(
        chat + "9", json={"requestId": str(uuid4()), "text": "일정 확인"}
    ).is_success
    assert selected.get(chat + str(i + 1)).json()["items"][0]["text"] == "일정 확인"
    assert declined.get(chat + str(2 - i)).status_code == 404


def test_deadlines_and_eligibility(env, monkeypatch):
    core, client = env
    from backend import board

    brand, a = client(9), client(1)
    for change in [
        {"deadline": day(7)},
        {"budget": -1},
        {"products": []},
        {"kind": "X"},
    ]:
        assert brand.post("/api/board", json=dict(brief(), **change)).status_code == 400
    post = brand.post("/api/board", json=brief()).json()
    path = f"/api/board/{post}"
    assert a.post(path + "/apply", json=dict(bid(), sample=day(2))).status_code == 400
    for patch in [
        "review_status='pending'",
        "review_status='approved',active=0",
        "active=1,is_qa=1",
    ]:
        with core.transaction() as db:
            db.execute("UPDATE users SET " + patch + " WHERE id=1")
        assert a.post(path + "/apply", json=bid()).status_code == 403
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=0 WHERE id=1")
    key = a.post(path + "/apply", json=bid()).json()
    monkeypatch.setattr(board, "today", lambda: day(4))
    assert not client().get("/api/board").json()["items"]
    assert client(2).post(path + "/apply", json=bid()).status_code == 409
    assert brand.post(path + "/select", json={"bid": key}).is_success
