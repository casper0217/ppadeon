import test_policy

env = test_policy.env


def test_recovery_private_and_one_time(env, monkeypatch):
    from backend import recovery

    core, client = env
    member, guest = client(), client()
    sent = []
    monkeypatch.setattr(
        recovery, "deliver", lambda email, code: sent.append((email, code))
    )
    email = "qa-recovery@example.test"
    account = dict(
        email=email,
        role="brand",
        agree=True,
        mode="join",
        name="테스트",
        password="test-password-first",
    )
    assert member.post("/api/auth", json=account).is_success
    request, reset = "/api/password/request", "/api/password/reset"
    monkeypatch.delenv("PPA_SMTP_HOST", raising=False)
    assert guest.post(request, json=dict(email=email)).status_code == 503
    monkeypatch.setattr(recovery, "configured", lambda: True)
    unknown = guest.post(request, json=dict(email="missing@example.test"))
    assert unknown.is_success and not sent
    assert guest.post(request, json=dict(email=email)).json() == unknown.json()
    first = sent[0][1]
    assert guest.post(request, json=dict(email=email)).is_success
    last = sent[-1][1]
    assert first != last
    with core.transaction() as db:
        tickets = db.execute(
            "SELECT token FROM sessions WHERE token LIKE 'recovery:%'"
        ).fetchall()
        assert len(tickets) == 1 and last not in tickets[0]["token"]
    info = dict(email=email, code=last, password="test-password-next")
    assert guest.post(reset, json=dict(info, code=first)).status_code == 400
    assert guest.post(reset, json=info).is_success
    assert sent[-1] == (email, None)
    assert member.get("/api/state").json()["user"] is None
    assert guest.get("/api/state").json()["user"] is None
    assert guest.post(reset, json=info).status_code == 400
    login = dict(mode="login", email=email, password=account["password"])
    assert member.post("/api/auth", json=login).status_code == 403
    assert member.post(
        "/api/auth", json=dict(login, password=info["password"])
    ).is_success
    assert guest.post(request, json=dict(email=email)).is_success
    with core.transaction() as db:
        db.execute("UPDATE sessions SET expires=0 WHERE token LIKE 'recovery:%'")
    assert guest.post(reset, json=dict(info, code=sent[-1][1])).status_code == 400
    assert guest.post(request, json=dict(email=email)).status_code == 429
