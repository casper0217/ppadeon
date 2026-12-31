"""Optional integration tests. In-process Moto only. No AWS or live DB credentials."""

from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from fastapi import HTTPException
from test_deliveries import archive, job, photo, upload  # noqa: F401
from test_policy import env  # noqa: F401

boto3 = pytest.importorskip("boto3")
moto = pytest.importorskip("moto")


@pytest.fixture
def bucket(monkeypatch):
    from backend import aws_store

    monkeypatch.setenv("PPA_RELEASE", "qa")
    with (
        moto.mock_aws(),
        patch(
            "botocore.httpsession.URLLib3Session.send",
            side_effect=AssertionError("No AWS network"),
        ),
    ):
        client = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
            endpoint_url="https://s3.amazonaws.com",
        )
        name = "qa-storage-test"
        client.create_bucket(Bucket=name)
        target = aws_store.S3Store(client, name, "123456789012")
        monkeypatch.setattr(aws_store, "store", lambda: target)
        yield target


def test_release_sample_keys_match_catalog():
    from backend.aws_store import validate
    from backend.cuts import IMAGES

    for image in IMAGES.values():
        name = image["image_url"].rsplit("/", 1)[-1]
        validate("releases/qa/samples/" + name, "image/webp")
    for invalid in ("../K01_MD_001.webp", "K01_MD_01.webp", "K01_unknown.webp"):
        with pytest.raises(HTTPException):
            validate("releases/qa/samples/" + invalid, "image/webp")


def test_s3_private_storage_and_no_overwrite(bucket, monkeypatch):
    from backend import cloud, storage

    monkeypatch.setattr(cloud, "AWS", True)
    bucket.client.put_public_access_block(
        Bucket=bucket.args["Bucket"],
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": False,
        },
    )
    with pytest.raises(RuntimeError, match="public access"):
        bucket.check()
    key = "a" * 36 + ".png"
    assert not storage.put_or_reuse(key, b"first")
    assert storage.put_or_reuse(key, b"first")
    with pytest.raises(HTTPException) as collision:
        storage.put_or_reuse(key, b"different")
    assert collision.value.status_code == 409
    assert storage.get(key) == b"first"
    assert [r["name"] for r in storage.list_root_objects()] == [key]
    with pytest.raises(HTTPException):
        bucket.read("photos/../../x.png", "image/png")
    storage.delete(key)
    assert list(storage.list_root_objects()) == []


def test_aws_zip_and_installer_permissions(job, bucket, monkeypatch):  # noqa: F811
    from backend import cloud, packages

    core, client = job
    studio, brand, stranger, admin, guest = (
        client(1),
        client(9),
        client(2),
        client(10),
        client(),
    )
    monkeypatch.setattr(cloud, "AWS", True)
    monkeypatch.setattr(cloud, "CLOUD", True)
    monkeypatch.setattr(cloud, "postgres", lambda: False)
    monkeypatch.setattr(cloud, "remote_storage", lambda: True)
    monkeypatch.setattr(cloud, "ORIGIN", "https://qa.invalid")
    monkeypatch.setenv("PPA_ADMIN_IPS", "192.0.2.8")
    for c in [studio, brand, stranger, admin, guest]:
        c.headers["origin"] = cloud.ORIGIN
    real = packages.build_tool(core.ROOT.parent, "delivery")
    bucket.put("releases/qa/installers/delivery.zip", real, "application/zip")
    assert studio.get("/api/studio/tools/delivery").content == real
    for c in (brand, guest):
        assert c.get("/api/studio/tools/delivery").status_code == 403
    assert admin.get("/api/state").status_code == 403
    admin.headers["x-ppa-client"] = "192.0.2.8"
    assert admin.get("/api/state").status_code == 200
    assert (
        admin.post("/api/admin/qa-login/1", json={"password": "never"}).status_code
        == 404
    )
    assert upload(stranger, archive()).status_code in (403, 404)
    assert upload(studio, archive(content=b"invalid")).status_code == 400
    result = upload(studio, archive())
    assert result.status_code == 200, result.text
    key = result.json()["id"]
    url = "/api/jobs/1/deliveries/" + key
    assert not (core.DATA / "deliveries" / (key + ".zip")).exists()
    for c in (brand, studio):
        response = c.get(url)
        assert response.status_code == 200
        assert ZipFile(BytesIO(response.content)).read("코트/정면.png") == photo()
    for c in (guest, stranger, admin):
        assert c.get(url).status_code in (403, 404)
    with core.transaction() as db:
        db.execute("UPDATE users SET active=0 WHERE id=9")
    assert brand.get(url).status_code == 403


def test_rds_requires_strict_tls_and_separate_roles(tmp_path, monkeypatch):
    from backend.aws_store import database_options

    monkeypatch.setenv("AWS_REGION", "ap-northeast-2")
    ca = tmp_path / "test-ca.crt"
    ca.touch()
    monkeypatch.setenv("PPA_DB_CA", str(ca))
    fake = (
        "postgresql://ppadeon_api:example@db.name.ap-northeast-2.rds.amazonaws.com/qa"
    )
    assert database_options(fake, api=True)["sslmode"] == "verify-full"
    for dsn in (
        fake + "?sslmode=disable",
        fake.replace("rds.amazonaws.com", "example.com"),
        fake.replace("ppadeon_api", "admin"),
    ):
        with pytest.raises(RuntimeError):
            database_options(dsn, api=True)
    with pytest.raises(RuntimeError):
        database_options(fake, api=False)
