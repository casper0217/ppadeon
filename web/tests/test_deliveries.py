import stat
from io import BytesIO
from uuid import UUID, uuid4
from zipfile import ZipFile, ZipInfo

import pytest
from PIL import Image
from test_policy import env  # noqa: F401


def photo():
    buf = BytesIO()
    Image.new("RGB", (42, 32), "navy").save(buf, "PNG")
    return buf.getvalue()


def archive(name="코트/정면.png", content=None):
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr(name, photo() if content is None else content)
    return buf.getvalue()


@pytest.fixture
def job(request):
    core, client = request.getfixturevalue("env")
    with core.transaction() as db:
        db.execute("INSERT INTO users (id,name,role) VALUES(501,'모노 브랜드','brand')")
        for number in [1, 2]:
            doc = {
                "status": "본 촬영",
                "samples": [{"result": "샘플 승인"}],
                "events": [],
                "cuts": ["정면"],
                "files": [[]],
            }
            db.execute(
                "INSERT INTO jobs(id,studio,brand,doc) VALUES(?,1,9,?)",
                (number, core.encode(doc)),
            )
    return core, client


def upload(c, data, revision=0):
    return c.post(
        f"/api/jobs/1/deliveries?revision={revision}",
        headers={"content-type": "application/zip"},
        content=data,
    )


def test_role_and_tenant_isolation(job):
    core, client = job
    studio, brand, outsider, guest, admin, other = (
        client(1),
        client(9),
        client(2),
        client(),
        client(10),
        client(),
    )
    other.cookies.set(core.COOKIE, "another-user")
    with core.transaction() as db:
        db.execute(
            "INSERT INTO sessions VALUES(?,501,9999999999)", (core.session_id(other),)
        )
    for tool, file in [("delivery", "Delivery.html"), ("otgyeol", "app/start.py")]:
        endpoint = f"/api/studio/tools/{tool}"
        package = ZipFile(BytesIO(studio.get(endpoint).content))
        assert file in package.namelist()
        assert not any(
            ".env" in name or name.endswith(".onnx") for name in package.namelist()
        )
        for c in [guest, brand, admin]:
            assert c.get(endpoint).status_code == 403
    for c in [guest, brand, outsider, admin, other]:
        assert upload(c, archive()).status_code in (403, 404)
    result = upload(studio, archive())
    assert result.status_code == 200, result.text
    key = result.json()["id"]
    assert UUID(key).version == 4
    url = f"/api/jobs/1/deliveries/{key}"
    for c in (studio, brand):
        got = c.get(url)
        assert got.status_code == 200
        assert "no-store" in got.headers["cache-control"]
        assert ZipFile(BytesIO(got.content)).read("코트/정면.png") == photo()
    for c in (other, guest, admin, outsider):
        assert c.get(url).status_code in (403, 404)
        assert key not in c.get("/api/state").text
    for path in [
        url.replace("/1/", "/2/"),
        url.replace(key, str(uuid4())),
        f"/deliveries/{key}.zip",
    ]:
        assert brand.get(path).status_code in (403, 404)
    assert upload(studio, archive()).status_code == 409
    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE id=1")
        db.execute("UPDATE jobs SET studio=2 WHERE id=1")
    assert studio.get("/api/studio/tools/delivery").status_code == 403
    for c in (studio, brand, outsider):
        assert c.get(url).status_code in (403, 404)


def test_zip_revision_fee_and_settlement(job):
    core, client = job
    studio, brand = client(1), client(9)
    with core.transaction() as db:
        doc = core.decode(db.execute("SELECT doc FROM jobs WHERE id=1").fetchone()["doc"])
        doc.update(workflowVersion=2, quotes=[dict(testCost=0, mainCost=50000, editCost=0, otherCost=0)])
        db.execute("UPDATE jobs SET doc=? WHERE id=1", (core.encode(doc),))

    def act(c, action, version, **fields):
        response = c.post("/api/job", json=dict(id=1, action=action, version=version, **fields))
        assert response.status_code == 200, response.text

    first = upload(studio, archive()).json()["id"]
    act(brand, "reviseZip", 1, packageId=first, note="밝기 조정")
    second = upload(studio, archive(), 2).json()["id"]
    act(brand, "reviseZip", 3, packageId=second, note="추가 합성")
    assert upload(studio, archive(), 4).status_code == 409
    act(studio, "proposeFee", 4, amount=5000, note="추가 합성")
    assert upload(studio, archive(), 5).status_code == 409
    act(brand, "approveFee", 5)
    third = upload(studio, archive(), 6).json()["id"]
    act(brand, "approveZip", 7, packageId=third)
    saved = brand.get("/api/state").json()["jobs"][-1]
    assert saved["revisionCount"] == 2
    assert saved["settlement"] == {"state": "정산 대기", "amount": 55000}


def test_receipt_does_not_authorize_or_approve(job):
    _, client = job
    studio, brand = client(1), client(9)
    key = upload(studio, archive()).json()["id"]
    data = dict(id=1, action="ackZip", version=1, packageId=key)
    assert studio.post("/api/job", json=data).status_code == 403
    assert brand.post("/api/job", json=dict(data, packageId="wrong")).status_code == 403
    assert brand.post("/api/job", json=data).is_success
    doc = studio.get("/api/state").json()["jobs"][-1]
    assert doc["status"] == "납품 검수" and doc["deliveries"][0]["received"]
    assert brand.post("/api/job", json=dict(data, version=2)).status_code == 400
    assert brand.post("/api/job", json=dict(data, version=2, action="approveZip")).is_success


def test_review_and_replacement(job):
    _, client = job
    studio, brand = client(1), client(9)
    first = upload(studio, archive()).json()["id"]

    def act(c, action, key, version):
        return c.post(
            "/api/job",
            json={
                "id": 1,
                "action": action,
                "version": version,
                "packageId": key,
                "note": "밝기 조정",
                "index": 0,
            },
        )

    assert act(studio, "approveZip", first, 1).status_code == 403
    assert act(brand, "pass", first, 1).status_code == 400
    assert act(brand, "reviseZip", first, 1).status_code == 200
    second = upload(studio, archive(), 2).json()["id"]
    assert first != second
    assert act(brand, "approveZip", first, 3).status_code == 403
    assert act(brand, "approveZip", second, 3).status_code == 200
    saved = brand.get("/api/state").json()["jobs"][-1]
    assert saved["status"] == "완료"
    assert [v["status"] for v in saved["deliveries"]] == ["수정 요청", "승인"]
    assert upload(studio, archive(), 4).status_code == 409


@pytest.mark.parametrize(
    "name",
    [
        "../x.png",
        r"..\x.png",
        "x.zip",
        "C:/x.png",
        "x.exe",
        "CON.png",
        "file:stream.png",
    ],
)
def test_unsafe_members(job, name):
    core, client = job
    assert upload(client(1), archive(name)).status_code == 400
    assert not list((core.DATA / "deliveries").glob("*.zip"))


def test_validation_and_stage(job):
    core, client = job
    studio = client(1)
    link = ZipInfo("link.png")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    for raw in [
        b"x" * 256,
        archive(link),
        archive(content=b"not an image"),
        archive("wrong.jpg"),
    ]:
        assert upload(studio, raw).status_code == 400
    with core.transaction() as db:
        db.execute(
            "UPDATE jobs SET doc=? WHERE id=1",
            (core.encode({"events": [], "status": "견적 검토"}),),
        )
    assert upload(studio, archive()).status_code == 409
    assert not list((core.DATA / "deliveries").glob("*.zip"))


def test_limits_and_versioned_files(job, monkeypatch):
    from backend import deliveries

    core, client = job
    studio = client(1)
    content = BytesIO()
    with ZipFile(content, "w") as z:
        z.writestr("a.png", photo())
        z.writestr("A.png", photo())
    assert upload(studio, content.getvalue()).status_code == 400
    raw = archive()
    monkeypatch.setattr(deliveries, "MAX_IMAGE", 5)
    assert upload(studio, raw).status_code == 400
    assert upload(studio, raw, 3).status_code == 409
    assert not list((core.DATA / "deliveries").glob("*.zip"))
    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE id=1")
    assert upload(studio, raw).status_code == 403


def test_missing_cuts_and_compressed_photos(job):
    core, client = job
    studio = client(1)
    with core.transaction() as db:
        doc = core.decode(
            db.execute("SELECT doc FROM jobs WHERE id=1").fetchone()["doc"]
        )
        doc["cuts"].append("후면")
        doc["files"].append([])
        db.execute("UPDATE jobs SET doc=? WHERE id=1", (core.encode(doc),))
    assert upload(studio, archive()).status_code == 400
    assert not list((core.DATA / "deliveries").glob("*.zip"))
    buf, jpeg = BytesIO(), BytesIO()
    Image.new("RGB", (20, 32), "white").save(jpeg, "JPEG")
    with ZipFile(buf, "w", compression=8) as z:
        z.writestr("상품/", b"")
        z.writestr("상품/정면.jpg", jpeg.getvalue())
        z.writestr("상품/후면.png", photo())
    assert upload(studio, buf.getvalue()).status_code == 200
