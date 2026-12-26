import logging
import re
import secrets
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
from sqlite3 import Connection, Row
from tempfile import SpooledTemporaryFile
from typing import Annotated
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from PIL import Image, ImageOps
from starlette.background import BackgroundTask

from . import cloud, core, storage
from .core import (
    PRICE_UNITS,
    SPECIALTIES,
    check,
    encode,
    me,
    number,
    public,
    require,
    string,
    tx,
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/api/upload")
def upload(file: UploadFile, req: Request, job: int = 0):
    key = None
    stored = False
    inserted = False
    try:
        with core.write_transaction(req) as db:
            u = me(req, db)
            key, raw = prepare_upload(file, job, u, db)
            lock_upload(db, key)
            if cloud.postgres():
                storage.put(key, raw)
                stored = True
            else:
                stored = True
                (core.DATA / key).write_bytes(raw)
            db.execute(
                "INSERT INTO photos (id,owner,job,public,content_digest) VALUES(?,?,?,0,?)",
                (key, u["id"], job, sha256(raw).hexdigest() if job else None),
            )
            inserted = True
    except Exception as exc:
        if stored and recover_upload(req, key, inserted):
            return "/api/photo/" + key
        if isinstance(exc, OSError):
            raise HTTPException(503, "사진 저장소에 연결할 수 없습니다.") from None
        raise
    return "/api/photo/" + key


def lock_upload(db, key):
    if core.cloud.postgres():
        lock_id = int.from_bytes(bytes.fromhex(key[:16]), "big", signed=True)
        db.execute("SELECT pg_advisory_xact_lock(CAST(? AS bigint))", (lock_id,))


def recover_upload(req, key, inserted):
    try:
        if inserted:
            # Wait for the previous transaction to finish before interpreting a missing row.
            with core.write_transaction(req) as db:
                lock_upload(db, key)
                if db.execute("SELECT 1 FROM photos WHERE id=?", (key,)).fetchone():
                    return True
        if cloud.postgres():
            storage.delete(key)
        else:
            (core.DATA / key).unlink(missing_ok=True)
    except (HTTPException, OSError):
        logger.warning("Could not reconcile photo upload %s", key)
    return False


def prepare_upload(file, job, u, db):
    require(u and u["role"] == "studio")
    if job:
        owned = db.execute(
            "SELECT doc FROM jobs WHERE id=? AND studio=?", (job, u["id"])
        ).fetchone()
        require(
            owned
            and core.decode(owned["doc"])["status"]
            in ["샘플 촬영", "샘플 수정", "본 촬영", "수정 요청"]
        )
    raw = file.file.read(12_000_001)
    check(len(raw) <= 12_000_000, "사진은 12MB 이하로 올려 주세요.")
    try:
        im = Image.open(BytesIO(raw), formats=["JPEG", "PNG"])
        check(im.width * im.height <= 32000000, "사진 해상도가 너무 큽니다.")
        check(
            not getattr(im, "is_animated", False), "움직이는 이미지는 올릴 수 없습니다."
        )
        im.load()
        if not job:
            # Public portfolio derivatives contain no original metadata.
            clean = ImageOps.exif_transpose(im).convert("RGB")
            clean.thumbnail((1920, 1920))
            clean.info.clear()
            buf = BytesIO()
            clean.save(buf, format="JPEG", quality=90)
            raw = buf.getvalue()
    except (OSError, Image.DecompressionBombError, ValueError):
        check(False, "정상적인 JPG 또는 PNG 파일을 선택해 주세요.")
    key = secrets.token_hex(18) + (".jpg" if not job or im.format == "JPEG" else ".png")
    return key, raw


@router.get("/api/photo/{key}")
def photo(key: str, u=Depends(me), db=Depends(tx)):
    f = db.execute("SELECT * FROM photos WHERE id=?", (key,)).fetchone()
    submitted = False
    if f and u and u["role"] == "brand":
        row = db.execute(
            "SELECT doc FROM jobs WHERE id=? AND brand=?", (f["job"], u["id"])
        ).fetchone()
        if row:
            doc = core.decode(row["doc"])
            submitted = any(
                it.get("photo") == "/api/photo/" + key
                for group in [doc["samples"], *doc["files"]]
                for it in group
            )
    require(f and (f["public"] or u and (u["id"] == f["owner"] or submitted)))
    if cloud.postgres():
        return Response(storage.get(key), media_type=storage.content_type(key))
    return FileResponse(
        core.DATA / key,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/api/jobs/{job_id}/approved-photos.zip")
def approved_photos(
    job_id: int,
    u: Annotated[Row | None, Depends(me)],
    db: Annotated[Connection, Depends(tx)],
):
    require(u and u["role"] == "brand")
    job = db.execute(
        "SELECT studio, doc FROM jobs WHERE id=? AND brand=?", (job_id, u["id"])
    ).fetchone()
    require(job, "프로젝트를 찾을 수 없습니다.", 404)
    doc = core.decode(job["doc"])
    versions = doc["files"]
    require(
        doc["status"] == "완료"
        and bool(versions)
        and len(versions) == len(doc["cuts"])
        and all(items and items[-1]["result"] == "승인" for items in versions),
        "모든 필수 컷을 승인한 후 다운로드할 수 있습니다.",
        409,
    )

    photos = []
    for index, items in enumerate(versions, start=1):
        match = re.fullmatch(
            r"/api/photo/([0-9a-f]{36}\.(?:jpg|png))", items[-1]["photo"]
        )
        require(match, "승인본을 찾을 수 없습니다.", 404)
        key = match[1]
        require(
            db.execute(
                "SELECT 1 FROM photos WHERE id=? AND owner=? AND job=?",
                (key, job["studio"], job_id),
            ).fetchone(),
            "승인본을 찾을 수 없습니다.",
            404,
        )
        extension = key.rsplit(".", 1)[1]
        photos.append((key, f"cut-{index:02d}-v{len(items)}.{extension}"))

    # JPEG and PNG are already compressed. Larger archives spill to a temporary file.
    with ExitStack() as resources:
        output = resources.enter_context(SpooledTemporaryFile(max_size=8 * 1024 * 1024))
        try:
            with ZipFile(output, "w") as archive:
                for key, filename in photos:
                    if cloud.postgres():
                        archive.writestr(filename, storage.get(key))
                    else:
                        archive.write(core.DATA / key, filename)
        except FileNotFoundError as exc:
            raise HTTPException(404, "승인본을 찾을 수 없습니다.") from exc
        output.seek(0)
        return StreamingResponse(
            iter(lambda: output.read(1024 * 1024), b""),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="project-{job_id}.zip"',
                "Cache-Control": "private, no-store",
            },
            background=BackgroundTask(resources.pop_all().close),
        )


def asset(b, u, db, job):
    path = string(b, "photo")
    require(
        path.startswith("/api/photo/")
        and db.execute(
            "SELECT 1 FROM photos WHERE id=? AND owner=? AND job=?",
            (path[11:], u["id"], job),
        ).fetchone()
    )
    return path


def delivery_photo_digest(path, u, db, job, label):
    match = re.fullmatch(r"/api/photo/([0-9a-f]{36}\.(?:jpg|png))", path)
    row = match and db.execute(
        "SELECT content_digest FROM photos WHERE id=? AND owner=? AND job=?",
        (match[1], u["id"], job),
    ).fetchone()
    check(row, f"{label}에 올린 사진을 확인할 수 없습니다. 다시 선택해 주세요.")
    if row["content_digest"]:
        return row["content_digest"]

    # Photos uploaded before digests were stored can still be submitted.
    try:
        key = match[1]
        raw = storage.get(key) if cloud.postgres() else (core.DATA / key).read_bytes()
    except FileNotFoundError:
        raise HTTPException(400, f"{label}의 사진이 없습니다. 다시 올려 주세요.") from None
    return sha256(raw).hexdigest()


def service_rates(raw):
    check(
        isinstance(raw, list) and 1 <= len(raw) <= len(SPECIALTIES),
        "전문 분야를 한 개 이상 선택하세요.",
    )
    rates = []
    seen = set()
    for item in raw:
        check(isinstance(item, dict))
        specialty = item.get("specialty")
        unit = item.get("unit")
        check(
            specialty in SPECIALTIES and specialty not in seen,
            "전문 분야가 올바르지 않거나 중복되었습니다.",
        )
        check(unit in PRICE_UNITS, "가격 단위를 확인하세요.")
        price = number(item, "price")
        check(price > 0, "판매 금액은 1원 이상 입력하세요.")
        rates.append({"specialty": specialty, "unit": unit, "price": price})
        seen.add(specialty)
    return rates


@router.post("/api/profile")
def profile(b: dict, u=Depends(me), db=Depends(tx)):
    require(u and u["role"] == "studio")
    current = public(u)

    def owned_photo(path):
        if (
            isinstance(path, str)
            and path in (current.get("cover"), *current.get("gallery", []))
            and path.startswith("/photos/")
        ):
            return path
        return asset({"photo": path}, u, db, 0)

    cover = owned_photo(b.get("photo") or current.get("cover"))
    gallery = b.get("gallery", current.get("gallery", []))
    check(isinstance(gallery, list) and len(gallery) <= 5)
    paths = [cover] + [owned_photo(p) for p in gallery]
    check(len(set(paths)) == len(paths), "중복된 사진입니다.")
    check(cover, "대표 사진을 등록해 주세요.")
    activity_name = string(b, "activityName", 40)
    company = db.execute(
        "SELECT name FROM companies WHERE uid=?", (u["id"],)
    ).fetchone()
    if company:
        check(
            "".join(activity_name.split()).casefold()
            != "".join(company["name"].split()).casefold(),
            "사업자명과 다른 입점 활동명을 입력하세요.",
        )
    rates = service_rates(b.get("services"))
    info = {
        "cover": cover,
        "gallery": gallery,
        "city": string(b, "city", 40) if b.get("city") else "",
        "category": string(b, "category", 20),
        "price": min(rate["price"] for rate in rates),
        "services": rates,
        "bio": string(b, "bio", 300),
    }
    db.execute("UPDATE photos SET public=0 WHERE owner=? AND job=0", (u["id"],))
    db.executemany(
        "UPDATE photos SET public=1 WHERE id=? AND owner=? AND job=0",
        [(p[11:], u["id"]) for p in paths if p.startswith("/api/photo/")],
    )
    db.execute(
        "UPDATE users SET name=?,profile=? WHERE id=?",
        (activity_name, encode(info), u["id"]),
    )
