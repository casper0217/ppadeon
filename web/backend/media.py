import re
import secrets
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
from sqlite3 import Connection, Row
from tempfile import SpooledTemporaryFile
from typing import Annotated
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from PIL import Image, ImageOps
from . import cloud, core, cuts, storage, operations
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
from .media_trace import request_trace
from .freelance import professional_info

router = APIRouter()
MAX_PHOTOS = 100  # 대표 사진 포함
ZIP_READS_PER_REQUEST = 2
ZIP_READS_PER_PROCESS = 8
zip_storage_reads = ThreadPoolExecutor(
    max_workers=ZIP_READS_PER_PROCESS, thread_name_prefix="approved-zip-read"
)


class ApprovedZipResponse(StreamingResponse):
    def __init__(self, output, job_id):
        self.output = output
        super().__init__(
            iter(lambda: output.read(1024 * 1024), b""),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="project-{job_id}.zip"',
                "Cache-Control": "private, no-store",
            },
        )

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.output.close()


@router.post("/api/upload")
def upload(file: UploadFile, req: Request, job: int = 0):
    trace = request_trace(req, "photo_upload")
    trace.project_id = job or None
    trace.stage = "db_connect"
    key = None
    stored = False
    inserted = False
    try:
        with core.write_transaction(req) as db:
            trace.stage = "upload_authorization"
            u = me(req, db)
            raw, extension = prepare_upload(file, job, u, db, trace)
            request_key = req.headers.get("idempotency-key")
            digest = sha256(raw).hexdigest() if job or request_key is not None else None
            key = upload_key(u["id"], job, request_key, digest) + extension
            trace.photo_id = key
            trace.stage = "db_lock"
            lock_upload(db, key)
            if request_key is not None:
                row = db.execute("SELECT owner,job FROM photos WHERE id=?", (key,)).fetchone()
                if row:
                    require(
                        row["owner"] == u["id"] and row["job"] == job,
                        "이 사진 업로드를 확인할 수 없습니다.",
                        409,
                    )
                    trace.recovery = "idempotent_replay"
                    return "/api/photo/" + key
            trace.stage = "storage_put"
            trace.log_checkpoint()
            if cloud.remote_storage():
                if request_key is None:
                    storage.put(key, raw)
                elif storage.put_or_reuse(key, raw):
                    trace.recovery = "stored_object_reused"
                stored = True
            else:
                stored = True
                (core.DATA / key).write_bytes(raw)
            trace.stage = "db_insert"
            db.execute(
                "INSERT INTO photos (id,owner,job,public,content_digest) VALUES(?,?,?,0,?)",
                (key, u["id"], job, digest if job else None),
            )
            inserted = True
            trace.stage = "db_commit"
    except Exception as exc:
        if stored:
            trace.recovery = recover_upload(req, key, inserted)
            if trace.recovery == "commit_confirmed":
                return "/api/photo/" + key
        elif (
            trace.stage == "storage_put"
            and isinstance(exc, HTTPException)
            and exc.status_code == 503
        ):
            trace.recovery = "storage_write_unconfirmed"
        if isinstance(exc, OSError):
            raise HTTPException(503, "사진 저장소에 연결할 수 없습니다.") from None
        raise
    return "/api/photo/" + key


def lock_upload(db, key):
    if core.cloud.postgres():
        lock_id = int.from_bytes(bytes.fromhex(key[:16]), "big", signed=True)
        db.execute("SELECT pg_advisory_xact_lock(CAST(? AS bigint))", (lock_id,))


def recover_upload(req, key, inserted):
    failure = "commit_check_failed" if inserted else "cleanup_failed"
    try:
        # A retry can acquire the same key as soon as the failed transaction ends.
        with core.write_transaction(req) as db:
            lock_upload(db, key)
            if db.execute("SELECT 1 FROM photos WHERE id=?", (key,)).fetchone():
                return "commit_confirmed"
            failure = "cleanup_failed"
            if cloud.remote_storage():
                storage.delete(key)
            else:
                (core.DATA / key).unlink(missing_ok=True)
    except (HTTPException, OSError):
        return failure
    return "object_removed"


def upload_key(owner, job, request_key, digest):
    if request_key is None:
        return secrets.token_hex(18)
    check(re.fullmatch(r"[0-9a-f]{32}", request_key), "사진 업로드 요청 키가 올바르지 않습니다.")
    # Scope retries to the same authenticated studio, project, and file contents.
    return sha256(f"photo-upload:{owner}:{job}:{request_key}:{digest}".encode()).hexdigest()[:36]


def prepare_upload(file, job, u, db, trace):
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
    trace.stage = "photo_validation"
    return validated_photo(file, core.PROJECT_PHOTO_BYTES if job else core.PORTFOLIO_BYTES, clean_copy=not job)


def validated_photo(file, limit, *, clean_copy):
    raw = file.file.read(limit + 1)
    check(len(raw) <= limit, f"사진은 {limit // 1_000_000}MB 이하로 올려 주세요.")
    try:
        im = Image.open(BytesIO(raw), formats=["JPEG", "PNG"])
        check(im.width * im.height <= 32000000, "사진 해상도가 너무 큽니다.")
        check(
            not getattr(im, "is_animated", False), "움직이는 이미지는 올릴 수 없습니다."
        )
        im.load()
        if clean_copy:
            # Portfolio and chat previews contain no original metadata.
            clean = ImageOps.exif_transpose(im).convert("RGB")
            clean.thumbnail((1920, 1920))
            clean.info.clear()
            buf = BytesIO()
            clean.save(buf, format="JPEG", quality=90)
            raw = buf.getvalue()
    except (OSError, Image.DecompressionBombError, ValueError):
        check(False, "정상적인 JPG 또는 PNG 파일을 선택해 주세요.")
    return raw, ".jpg" if clean_copy or im.format == "JPEG" else ".png"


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
    visible = f and f["public"]
    if visible and not cloud.DEMO_POSTGRES:
        owner = db.execute("SELECT review_status,active FROM users WHERE id=?", (f["owner"],)).fetchone()
        visible = owner and ((owner["review_status"] == "approved" and owner["active"])
                             or (u and u["role"] == "admin" and f["job"] == 0))
    require(f and (visible or u and (u["id"] == f["owner"] or submitted)))
    return photo_response(key)


def photo_response(key):
    media_type = storage.content_type(key)
    try:
        body = storage.get(key) if cloud.remote_storage() else (core.DATA / key).read_bytes()
    except FileNotFoundError:
        raise HTTPException(404, "사진을 찾을 수 없습니다.") from None
    except OSError:
        raise HTTPException(503, "사진 저장소에 연결할 수 없습니다.") from None
    return Response(
        body,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/api/jobs/{job_id}/approved-photos.zip")
def approved_photos(
    job_id: int,
    req: Request,
    u: Annotated[Row | None, Depends(me)],
    db: Annotated[Connection, Depends(tx)],
):
    trace = request_trace(req, "approved_zip")
    trace.project_id = job_id
    trace.stage = "approval_lookup"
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
        trace.select_cut(doc, index - 1, version=len(items))
        trace.stage = "approval_reference"
        path = items[-1].get("photo")
        key = ""
        if isinstance(path, str) and path.startswith("/api/photo/"):
            key = path.removeprefix("/api/photo/")
        require(storage.PHOTO_KEY.fullmatch(key), "승인본을 찾을 수 없습니다.", 404)
        trace.photo_id = key
        trace.stage = "approval_record"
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
    trace.clear_cut()
    trace.stage = "zip_build"
    try:
        with ExitStack() as resources:
            output = resources.enter_context(SpooledTemporaryFile(max_size=8 * 1024 * 1024))
            with ZipFile(output, "w") as archive:
                if cloud.remote_storage():
                    write_remote_zip(archive, photos, doc, trace)
                else:
                    for index, (key, filename) in enumerate(photos):
                        trace.select_cut(doc, index, key, version=len(versions[index]))
                        trace.stage = "storage_get"
                        try:
                            raw = (core.DATA / key).read_bytes()
                        except FileNotFoundError:
                            raise HTTPException(404, "승인본을 찾을 수 없습니다.") from None
                        trace.stage = "zip_build"
                        archive.writestr(filename, raw)
                        del raw
            output.seek(0)
            response = ApprovedZipResponse(output, job_id)
            resources.pop_all()
    except OSError:
        message = (
            "사진 저장소에 연결할 수 없습니다." if trace.stage == "storage_get"
            else "승인본 ZIP을 만들 수 없습니다. 잠시 후 다시 시도해 주세요."
        )
        raise HTTPException(503, message) from None
    trace.clear_cut()
    trace.stage = "zip_ready"
    return response


def write_remote_zip(archive, photos, doc, trace):
    remaining = iter(photos)
    pending = deque()
    try:
        for _ in range(min(len(photos), ZIP_READS_PER_REQUEST)):
            photo_id, _ = next(remaining)
            pending.append(zip_storage_reads.submit(storage.get, photo_id))
        for index, (key, filename) in enumerate(photos):
            trace.select_cut(doc, index, key, version=len(doc["files"][index]))
            trace.stage = "storage_get"
            raw = pending.popleft().result()
            trace.stage = "zip_build"
            archive.writestr(filename, raw)
            del raw
            next_photo = next(remaining, None)
            if next_photo is not None:
                pending.append(zip_storage_reads.submit(storage.get, next_photo[0]))
    finally:
        for future in pending:
            future.cancel()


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


def delivery_photo_digest(path, u, db, job, label, trace, *, preserved=False):
    match = isinstance(path, str) and re.fullmatch(r"/api/photo/([0-9a-f]{36}\.(?:jpg|png))", path)
    trace.photo_id = match[1] if match else None
    trace.stage = "photo_record"
    row = match and db.execute(
        "SELECT content_digest FROM photos WHERE id=? AND owner=? AND job=?",
        (match[1], u["id"], job),
    ).fetchone()
    if preserved and not row:
        return None
    check(row, f"{label}에 올린 사진을 확인할 수 없습니다. 다시 선택해 주세요.")
    if row["content_digest"]:
        return row["content_digest"]

    # Photos uploaded before digests were stored can still be submitted.
    trace.stage = "storage_get"
    try:
        key = match[1]
        raw = storage.get(key) if cloud.remote_storage() else (core.DATA / key).read_bytes()
    except FileNotFoundError:
        if preserved:
            return None
        raise HTTPException(400, f"{label}의 사진이 없습니다. 다시 올려 주세요.") from None
    except HTTPException as exc:
        if preserved and exc.status_code == 404:
            return None
        raise
    return sha256(raw).hexdigest()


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


def held_services(profile):
    """컷 종류를 정하지 못해 숨긴 상품. 스튜디오가 저장해도 가격을 잃지 않게 남긴다."""
    held = []
    for old, new in zip(profile.get("services") or [],
                        cuts.resolve(profile, public=False).get("services") or []):
        if new.get("status") == cuts.UNSURE and old["specialty"] in cuts.RETIRED:
            held.append(old)
    return held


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
    if operations.review_enabled():
        u = db.execute(core.locked("SELECT * FROM users WHERE id=?"), (u["id"],)).fetchone()
    current = cuts.with_catalog_photos(public(u))
    personal = current.get("memberType") == "freelancer"
    if personal:
        require(u["active"])
        professional = professional_info(b.get("freelance"))
    else:
        check("freelance" not in b, "회원 정보를 먼저 확인하세요.")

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
    check(isinstance(gallery, list) and len(gallery) < MAX_PHOTOS,
          f"포트폴리오는 대표 사진 포함 최대 {MAX_PHOTOS}장까지 등록할 수 있습니다.")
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
    # 통합 목록에 있는 사진은 확인된 컷 종류를 쓰므로 여기서 바꾸지 않는다.
    known = cuts.image_ids(current)
    single = rates[0]["specialty"] if len(rates) == 1 else ""
    shots = b.get("workShots", [single] * len(paths))
    check(
        isinstance(shots, list)
        and len(shots) == len(paths)
        and all(
            shot in SPECIALTIES or (path in known and not shot)
            for shot, path in zip(shots, paths)
        ),
        "사진마다 컷 종류를 선택하세요.",
    )
    if personal:
        check(len(rates) == 1 and rates[0]["specialty"] in shots,
              "대표 컷 종류와 일치하는 포트폴리오 사진이 필요합니다.")
        string(b, "city", 40)
    files = b.get("workFiles", [""] * len(paths))
    check(isinstance(files, list) and len(files) == len(paths))
    for i, (file, shot, path) in enumerate(zip(files, shots, paths), 1):
        check(
            path in known or cuts.fits(shot, works[i - 1]),
            f"사진 {i}: 제품 단독컷은 잡화 사진에만 고를 수 있습니다.",
        )
        written = cuts.parse_filename(file)["cut"] if isinstance(file, str) else ""
        check(
            path in known or not written or written == shot,
            f"사진 {i}의 파일 이름에는 {written}이라고 적혀 있습니다. 컷 종류를 확인하세요.",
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
        "services": rates + held_services(current),
        "bio": string(b, "bio", 300),
        **studio_page(b, current),
    }
    info["memberType"] = "freelancer" if personal else "business"
    if personal:
        info["freelance"] = professional
    if known:
        info["workImages"] = [known.get(path) for path in paths]
        if current.get("imageCode"):
            info["imageCode"] = current["imageCode"]
    if current.get("isQA") and current.get("portfolioCode"):
        info["portfolioCode"] = current["portfolioCode"]
        if current.get("photoSource") == "local":
            info["photoSource"] = "local"
    db.execute("UPDATE photos SET public=0 WHERE owner=? AND job=0", (u["id"],))
    db.executemany(
        "UPDATE photos SET public=1 WHERE id=? AND owner=? AND job=0",
        [(p[11:], u["id"]) for p in paths if p.startswith("/api/photo/")],
    )
    db.execute(
        ("UPDATE users SET name=?,profile=?,review_status='pending',review_reason='',review_version=review_version+1 WHERE id=?"
         if operations.review_enabled() else "UPDATE users SET name=?,profile=? WHERE id=?"),
        (activity_name, encode(info), u["id"]),
    )
