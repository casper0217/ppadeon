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
    MAX_CUTS,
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
MAX_PHOTOS = 12  # 대표 사진 포함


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
        "컷 상품을 한 개 이상 선택하세요.",
    )
    rates = []
    seen = set()
    for item in raw:
        check(isinstance(item, dict))
        specialty = item.get("specialty")
        unit = item.get("unit")
        check(
            specialty in SPECIALTIES and specialty not in seen,
            "컷 상품이 올바르지 않거나 중복되었습니다.",
        )
        check(unit in PRICE_UNITS, "가격 단위를 확인하세요.")
        price = number(item, "price")
        check(price > 0, "판매 금액은 1원 이상 입력하세요.")
        cuts = item.get("maxCuts", MAX_CUTS)
        check(
            type(cuts) is int and 1 <= cuts <= MAX_CUTS,
            f"SKU당 최대 컷 수는 1~{MAX_CUTS}컷으로 입력하세요.",
        )
        rates.append(
            {
                "specialty": specialty,
                "unit": unit,
                "price": price,
                "maxCuts": cuts,
                "tags": text_lines(item.get("tags", []), 6, 20),
            }
        )
        seen.add(specialty)
    return rates


def clothing_categories(b):
    """1~8 kinds per studio. Older clients send a single `category`."""
    raw = b.get("categories", [b.get("category")])
    check(
        isinstance(raw, list) and 1 <= len(raw) <= 8,
        "촬영 분류를 한 개 이상 선택하세요.",
    )
    categories = [string({"category": item}, "category", 20) for item in raw]
    check(len(set(categories)) == len(categories), "중복된 촬영 분류입니다.")
    return categories


def text_lines(raw, count, length):
    check(isinstance(raw, list) and len(raw) <= count, f"{count}줄 이하로 입력하세요.")
    lines = [string({"line": item}, "line", length) for item in raw]
    check(len(set(lines)) == len(lines), "같은 내용이 두 번 입력되었습니다.")
    return lines


def discount_tiers(raw):
    """컷 수가 늘수록 할인율도 커지는 구간만 받는다."""
    check(isinstance(raw, list) and len(raw) <= 4, "할인 구간은 4개까지 입력하세요.")
    tiers = []
    for item in raw:
        check(isinstance(item, dict))
        low, percent = item.get("min"), item.get("percent")
        check(
            type(low) is int
            and type(percent) is int
            and 2 <= low <= 30
            and 1 <= percent <= 50,
            "할인은 2~30컷, 1~50% 사이로 입력하세요.",
        )
        check(
            not tiers or low > tiers[-1]["min"] and percent > tiers[-1]["percent"],
            "컷 수가 많은 구간일수록 할인율을 높게 입력하세요.",
        )
        tiers.append({"min": low, "percent": percent})
    return tiers


def studio_page(b, current):
    """스튜디오 전용 페이지의 선택 항목. 보내지 않은 항목은 그대로 둔다."""
    page = {
        key: current[key]
        for key in (
            "detail process discounts includes extras prep leadDays revisions "
            "minCuts prepDays testDays editDays"
        ).split()
        if key in current
    }
    if "detail" in b:
        page["detail"] = string(b, "detail", 1000) if b["detail"] else ""
    if "discounts" in b:
        page["discounts"] = discount_tiers(b["discounts"])
    for key, count, length in (
        ("process", 8, 120),
        ("includes", 8, 60),
        ("extras", 8, 60),
        ("prep", 8, 120),
    ):
        if key in b:
            page[key] = text_lines(b[key], count, length)
    for key, low, high in (
        ("leadDays", 1, 60),
        ("revisions", 0, 10),
        ("minCuts", 1, 30),
        ("prepDays", 0, 20),
        ("testDays", 1, 20),
        ("editDays", 1, 30),
    ):
        if key in b:
            value = b[key]
            check(
                value is None or type(value) is int and low <= value <= high,
                "작업일, 수정 횟수, 최소 컷 수를 확인하세요.",
            )
            page[key] = value
    return page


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
    check(isinstance(gallery, list) and len(gallery) < MAX_PHOTOS)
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
        "사진마다 촬영 분류를 선택하세요.",
    )
    offered = [rate["specialty"] for rate in rates]
    shots = b.get("workShots", [offered[0]] * len(paths))
    check(
        isinstance(shots, list)
        and len(shots) == len(paths)
        and all(item in offered for item in shots),
        "사진마다 컷 상품을 선택하세요.",
    )
    info = {
        "cover": cover,
        "gallery": gallery,
        "city": string(b, "city", 40) if b.get("city") else "",
        "category": categories[0],
        "categories": categories,
        "workCategories": works,
        "workShots": shots,
        "price": min(rate["price"] for rate in rates),
        "services": rates,
        "bio": string(b, "bio", 300),
        **studio_page(b, current),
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
