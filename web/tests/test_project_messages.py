from uuid import uuid4

import test_policy

env = test_policy.env


def test_private_conversation(env):
    core, client = env
    brand, studio, other, admin = map(client, [9, 1, 2, 10])
    with core.transaction() as db:
        for i in (11, 12):
            db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(?,9,1,'{}')", (i,))
    path = "/api/jobs/11/messages"
    b, s = path + "?account=9", path + "?account=1"
    unread = "/api/messages/unread?account=1"
    payload = dict(requestId=str(uuid4()), text="  시안 확인\n부탁해요  ")
    assert client().get(b).status_code == 403
    assert admin.get(path + "?account=10").status_code == 403
    assert studio.get(b).status_code == 409
    assert brand.post(b, json={**payload, "text": " "}).status_code == 400
    assert brand.post(b, json={**payload, "sender": 1}).status_code == 422
    assert brand.post(b, json={**payload, "text": "a" * 2001}).status_code == 422
    first = brand.post(b, json=payload).json()
    assert first["id"] == brand.post(b, json=payload).json()["id"]
    assert brand.post(b, json={**payload, "text": "변경"}).status_code == 409
    assert other.get(path + "?account=2").status_code == 404
    assert other.post(path + "?account=2", json=payload).status_code == 404
    assert (
        other.post(path + "/read?account=2", json={"through": first["id"]}).status_code
        == 404
    )
    assert other.get("/api/messages/unread?account=2").json() == {}
    assert brand.get("/api/jobs/12/messages?account=9").json()["items"] == []
    assert studio.get(unread).json() == {"11": 1}
    assert "no-store" in studio.get(s).headers["cache-control"]
    message = studio.get(s).json()["items"][0]
    assert message["text"] == payload["text"].strip() and not message["mine"]
    assert not brand.get(b).json()["items"][0]["seen"]
    assert studio.post(
        path + "/read?account=1", json={"through": first["id"]}
    ).is_success
    assert brand.get(b).json()["items"][0]["seen"]
    assert studio.get(unread).json() == {}
    assert studio.post(
        s, json=dict(requestId=str(uuid4()), text="확인했어요")
    ).is_success
    assert client(9).get(b).json()["items"][1]["text"] == "확인했어요"
    with core.transaction() as db:
        assert db.execute("SELECT doc FROM jobs WHERE id=11").fetchone()["doc"] == "{}"
        db.execute("UPDATE users SET active=0 WHERE id=1")
    assert studio.get(s).status_code == 403
    assert studio.post(s, json=payload).status_code == 403


def test_private_images_are_scoped_and_retryable(env):
    from io import BytesIO

    from PIL import Image

    core, client = env
    with core.transaction() as db:
        for i in (11, 12):
            db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(?,9,1,'{}')", (i,))
    url = "/api/jobs/11/messages"
    brand, studio, other = map(client, [9, 1, 2])
    buf = BytesIO()
    Image.new("RGB", (22, 17), "orange").save(buf, "PNG")
    files = {"file": ("example.png", buf.getvalue())}
    params = {"requestId": str(uuid4()), "text": "수정 예시"}
    send = url + "/image?account="
    assert other.post(send + "2", data=params, files=files).status_code == 404
    assert (
        brand.post(
            send + "9", data=params, files={"file": ("x.jpg", b"bad")}
        ).status_code
        == 400
    )
    result = brand.post(send + "9", data=params, files=files)
    assert result.is_success, result.text
    assert brand.post(send + "9", data=params, files=files).json() == result.json()
    assert (
        brand.post(
            send + "9", data=dict(params, text="다른 내용"), files=files
        ).status_code
        == 409
    )
    items = studio.get(url + "?account=1").json()["items"]
    assert len(items) == 1 and items[0]["image"] and items[0]["text"] == "수정 예시"
    base = url + f"/{items[0]['id']}/image?account="
    image = studio.get(base + "1")
    assert (
        image.headers["content-type"] == "image/jpeg"
        and "no-store" in image.headers["cache-control"]
    )
    assert studio.get(base.replace("11/", "12/") + "1").status_code == 404
    assert other.get(base + "2").status_code == 404
    assert client().get(base + "1").status_code == 403
    assert (
        brand.post(
            url + "?account=9",
            json={"requestId": str(uuid4()), "text": "ppadeon:image:v1:fake"},
        ).status_code
        == 400
    )
    assert studio.post(
        send + "1", data={"requestId": str(uuid4())}, files=files
    ).is_success
    assert brand.get(url + "?account=9").json()["items"][-1]["image"]


def test_page_boundaries_and_rate_limit(env):
    core, client = env
    with core.transaction() as db:
        db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(11,9,1,'{}')")
    brand = client(9)
    url = "/api/jobs/11/messages?account=9"
    for i in range(60):
        assert brand.post(
            url, json=dict(text=str(i), requestId=str(uuid4()))
        ).is_success
    assert (
        brand.post(url, json=dict(text="more", requestId=str(uuid4()))).status_code
        == 429
    )
    newest = brand.get(url).json()
    assert newest["more"] and len(newest["items"]) == 50
    older = brand.get(url + "&before=" + str(newest["items"][0]["id"])).json()
    assert not older["more"]
    assert [r["text"] for r in older["items"] + newest["items"]] == list(
        map(str, range(60))
    )
