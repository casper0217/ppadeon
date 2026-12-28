import re
import secrets
from contextlib import ExitStack
from io import BytesIO
from sqlite3 import Connection, Row
from tempfile import SpooledTemporaryFile
from typing import Annotated
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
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


@router.post("/api/upload")
def upload(file: UploadFile, job: int = 0, u=Depends(me), db=Depends(tx)):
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
    if cloud.CLOUD:
        storage.put(key, raw)
    else:
        (core.DATA / key).write_bytes(raw)
    db.execute("INSERT INTO photos VALUES(?,?,?,0)", (key, u["id"], job))
    return "/api/photo/" + key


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
    if cloud.CLOUD:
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
                    if cloud.CLOUD:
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


def clothing_categories(b):
    """1~3 kinds per studio. Older clients send a single `category`."""
    raw = b.get("categories", [b.get("category")])
    check(
        isinstance(raw, list) and 1 <= len(raw) <= 3,
        "촬영하는 의류를 1~3종 선택하세요.",
    )
    categories = [string({"category": item}, "category", 20) for item in raw]
    check(len(set(categories)) == len(categories), "중복된 의류 종류입니다.")
    return categories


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
    categories = clothing_categories(b)
    works = b.get("workCategories", [categories[0]] * len(paths))
    check(
        isinstance(works, list)
        and len(works) == len(paths)
        and all(item in categories for item in works),
        "사진마다 의류 종류를 선택하세요.",
    )
    info = {
        "cover": cover,
        "gallery": gallery,
        "city": string(b, "city", 40) if b.get("city") else "",
        "category": categories[0],
        "categories": categories,
        "workCategories": works,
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
