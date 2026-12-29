"""Private project deliveries. ZIP member names never become filesystem paths."""

import asyncio
import io
import re
import stat
import struct
import tempfile
import threading
import unicodedata
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from PIL import Image
from starlette.concurrency import run_in_threadpool

from . import cloud, core
from .core import check, decode, encode, locked, me, positive_id, require, tx
from .policy import ZIP_LIMIT

router = APIRouter()
slots = threading.BoundedSemaphore(2)
MAX_IMAGE = 24_000_000
MAX_IMAGES = 100
BAD_ZIP = "ZIP 파일을 확인하세요. 암호 없이 일반 ZIP으로 다시 압축해 주세요."
PRIVATE = {
    "Cache-Control": "private, no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def studio_only(u):
    require(
        u and u["role"] == "studio" and u["active"],
        "이용 중인 스튜디오 계정으로 로그인하세요.",
    )


@router.get("/api/studio/tools/{tool}")
def tools(tool: str, u: Annotated[Any, Depends(me)]):
    studio_only(u)
    require(not cloud.remote_storage(), "로컬 검증 전용입니다.", 503)
    root = core.ROOT.parent
    editor = root / "otgyeol"
    files = root / "studio-tools"
    if tool == "delivery":
        sources = [(files / name, name) for name in ("Install.cmd", "Delivery.html")]
    elif tool == "otgyeol":
        sources = [
            (files / name, name) for name in ("Install-Editor.cmd", "Start-Editor.cmd")
        ]
        sources += [
            (editor / name, name)
            for name in (
                "requirements-win312-tested.txt",
                "install_assets.py",
                "assets.json",
                "Otgyeol-Photoshop.jsx",
                "4.0 안내.txt",
            )
        ]
        sources += [
            (editor / "app" / name, "app/" + name)
            for name in (
                "balance.py",
                "cut.py",
                "detail.py",
                "engine.py",
                "local_ai.py",
                "pearls.py",
                "precision.py",
                "start.py",
                "studio.py",
                "editor.js",
                "index.html",
                "mark.ico",
                "style.css",
                "work-order.html",
                "work-order.js",
                "AI-sources.txt",
                "BiRefNet-LICENSE.txt",
                "SAM2-LICENSE.txt",
            )
        ]
    else:
        raise HTTPException(404)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for source, name in sources:
            require(
                source.is_file() and not source.is_symlink(),
                "설치 파일을 준비 중입니다.",
                503,
            )
            if name.endswith(".cmd"):
                archive.writestr(
                    name,
                    source.read_text(encoding="utf-8").replace("\n", "\r\n") + "\r\n",
                )
            else:
                archive.write(source, name)
    return Response(
        buf.getvalue(),
        media_type="application/zip",
        headers={
            **PRIVATE,
            "Content-Disposition": f'attachment; filename="ppadeon-{tool}-setup.zip"',
        },
    )


def validate_member(info, seen):
    # Keep valid product folders, reject ambiguous Windows paths and special files.
    name = unicodedata.normalize("NFC", info.filename)
    is_dir = info.is_dir()
    parts = (name[:-1] if is_dir else name).split("/")
    check(
        info.orig_filename == info.filename and len(name) <= 190 and len(parts) <= 8,
        BAD_ZIP,
    )
    for part in parts:
        check(
            part
            and not part.endswith((" ", "."))
            and len(part) <= 120
            and not re.search(
                r'[<>:"\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', part
            )
            and not re.match(
                r"(?i)^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\s*\.|$)", part
            ),
            "파일명 또는 폴더 경로를 확인해 주세요.",
        )
    key = "/".join(parts).casefold()
    check(key not in seen, "같은 경로에 중복된 파일이 있습니다.")
    seen.add(key)
    kind = stat.S_IFMT(info.external_attr >> 16)
    check(
        kind in (0, stat.S_IFDIR if is_dir else stat.S_IFREG)
        and not info.flag_bits & (1 | 64)
        and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
        BAD_ZIP,
    )
    if is_dir:
        check(not info.file_size, BAD_ZIP)
        return None
    ext = Path(name).suffix.lower()
    check(ext in (".jpg", ".jpeg", ".png"), "ZIP 안에는 JPG와 PNG 사진만 넣어 주세요.")
    check(
        0 < info.file_size <= MAX_IMAGE and info.file_size <= info.compress_size * 150,
        "사진 한 장은 24MB 이하이며 과도하게 압축된 파일은 사용할 수 없습니다.",
    )
    return name


def rebuild(raw, output):
    # Limit the central directory before ZipFile allocates a list of members.
    raw.seek(0)
    check(raw.read(4) == b"PK\x03\x04", BAD_ZIP)
    raw.seek(-22, 2)
    end = raw.tell()
    marker, disk, start, n_disk, count, size, offset, comment = struct.unpack(
        "<4s4H2IH", raw.read(22)
    )
    check(
        marker == b"PK\x05\x06"
        and not (disk or start or comment)
        and n_disk == count
        and 1 <= count <= 200
        and size <= 256_000
        and offset + size == end,
        BAD_ZIP,
    )
    seen = set()
    pixels = total = images = 0
    with (
        zipfile.ZipFile(raw, metadata_encoding="cp949") as source,
        zipfile.ZipFile(output, "w") as clean,
    ):
        check(len(source.infolist()) == count, BAD_ZIP)
        for item in source.infolist():
            name = validate_member(item, seen)
            if not name:
                continue
            images += 1
            total += item.file_size
            check(
                images <= MAX_IMAGES and total <= ZIP_LIMIT,
                "압축 해제 후 100장, 합계 128MB까지 가능합니다.",
            )
            with source.open(item) as member:
                data = member.read(MAX_IMAGE + 1)
            check(len(data) == item.file_size, BAD_ZIP)
            fmt = "PNG" if name.lower().endswith(".png") else "JPEG"
            check(
                data.endswith(b"IEND\xaeB\x60\x82" if fmt == "PNG" else b"\xff\xd9"),
                BAD_ZIP,
            )
            with Image.open(io.BytesIO(data), formats=[fmt]) as im:
                area = im.width * im.height
                pixels += area
                check(
                    area <= 32_000_000
                    and pixels <= 500_000_000
                    and not getattr(im, "is_animated", False),
                    "사진당 3,200만 화소, 전체 5억 화소 이하의 정지 이미지만 가능합니다.",
                )
                im.verify()
            with Image.open(io.BytesIO(data), formats=[fmt]) as im:
                im.load()
            # Preserve delivered pixels, embedded profiles and EXIF. Discard ZIP extra fields.
            clean.writestr(name, data)
    check(images, "사진이 없는 ZIP입니다.")
    return images


def project(req, db, job_id, revision, lock=False):
    u = me(req, db)
    studio_only(u)
    sql = "SELECT brand, studio, doc FROM jobs WHERE id=? AND studio=?"
    row = db.execute(locked(sql) if lock else sql, (job_id, u["id"])).fetchone()
    require(row, "프로젝트를 찾을 수 없습니다.", 404)
    doc = decode(row["doc"])
    packages = doc.get("deliveries", [])
    require(
        all(
            p["studio"] == row["studio"] and p["brand"] == row["brand"]
            for p in packages
        ),
        "발주 정보가 변경되었습니다.",
        409,
    )
    require(
        len(doc["events"]) == revision,
        "프로젝트가 변경되었습니다. 새로고침하세요.",
        409,
    )
    require(
        doc["status"] in ("본 촬영", "수정 요청")
        and not any(doc["files"])
        and doc["samples"]
        and doc["samples"][-1].get("result") == "샘플 승인",
        "샘플 승인 후 본 촬영 단계에서 ZIP 납품을 시작할 수 있습니다.",
        409,
    )
    require(len(packages) < 10, "프로젝트별 ZIP 10회 한도에 도달했습니다.", 409)
    return u, row, doc


def preflight(req, job_id, revision):
    with core.transaction() as db:
        u, row, _ = project(req, db, job_id, revision)
        return u["id"], row["brand"]


def publish(req, job_id, revision, pair, raw, folder):
    key = str(uuid4())
    dest = folder / (key + ".zip")
    created = False
    try:
        with dest.open("xb") as out:
            created = True
            try:
                images = rebuild(raw, out)
            except (
                zipfile.BadZipFile,
                zipfile.LargeZipFile,
                NotImplementedError,
                ValueError,
                OSError,
                RuntimeError,
                SyntaxError,
                EOFError,
                struct.error,
                zlib.error,
                Image.DecompressionBombError,
                OverflowError,
            ):
                raise HTTPException(400, BAD_ZIP) from None
        with core.write_transaction(req) as db:
            u, row, doc = project(req, db, job_id, revision, lock=True)
            require(pair == (u["id"], row["brand"]))
            check(
                images >= len(doc["cuts"]),
                f"요청한 {len(doc['cuts'])}컷 이상을 포함해 주세요.",
            )
            when = datetime.now().strftime("%Y.%m.%d %H:%M")
            packages = doc.setdefault("deliveries", [])
            packages.append(
                {
                    "id": key,
                    "studio": u["id"],
                    "brand": row["brand"],
                    "count": images,
                    "size": dest.stat().st_size,
                    "time": when,
                    "status": "검토 중",
                }
            )
            doc["status"] = "납품 검수"
            doc["events"].append(
                {
                    "time": when,
                    "by": u["name"],
                    "status": "납품 검수",
                    "note": f"편집본 ZIP v{len(packages)} · {images}장",
                }
            )
            db.execute("UPDATE jobs SET doc=? WHERE id=?", (encode(doc), job_id))
        return {"id": key}
    except BaseException:
        if created:
            dest.unlink(missing_ok=True)
        raise


@router.post("/api/jobs/{job_id}/deliveries")
async def upload(req: Request, job_id: int, revision: int):
    job_id = positive_id(job_id)
    require(not cloud.remote_storage(), "로컬 검증 전용입니다.", 503)
    check(
        req.headers.get("content-type") == "application/zip", "ZIP 파일만 가능합니다."
    )
    length = int(req.headers.get("content-length", "0"))
    require(22 <= length <= ZIP_LIMIT, "ZIP은 128MB까지 가능합니다.", 413)
    pair = await run_in_threadpool(preflight, req, job_id, revision)
    require(
        slots.acquire(blocking=False),
        "다른 파일을 검사 중입니다. 잠시 후 다시 시도하세요.",
        429,
    )
    try:
        folder = core.DATA / "deliveries"
        folder.mkdir(mode=0o700, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder) as raw:
            received = 0
            async with asyncio.timeout(180):
                async for chunk in req.stream():
                    received += len(chunk)
                    require(received <= length, "전송 용량이 일치하지 않습니다.", 413)
                    if chunk:
                        await run_in_threadpool(raw.write, chunk)
            check(received == length, BAD_ZIP)
            return await run_in_threadpool(
                publish, req, job_id, revision, pair, raw, folder
            )
    except TimeoutError:
        raise HTTPException(408, "전송 시간이 초과되었습니다.") from None
    except OSError:
        raise HTTPException(503, "파일을 저장할 수 없습니다.") from None
    finally:
        slots.release()


@router.get("/api/jobs/{job_id}/deliveries/{key}")
def download(
    job_id: int,
    key: UUID,
    u: Annotated[Any, Depends(me)],
    db: Annotated[Any, Depends(tx)],
):
    require(not cloud.remote_storage(), "로컬 검증 전용입니다.", 503)
    require(u and u["active"] and u["role"] in ("brand", "studio"))
    job_id = positive_id(job_id)
    column = "brand" if u["role"] == "brand" else "studio"
    row = db.execute(
        f"SELECT brand,studio,doc FROM jobs WHERE id=? AND {column}=?",
        (job_id, u["id"]),
    ).fetchone()
    missing = "납품 파일을 찾을 수 없습니다."
    require(row and key.version == 4, missing, 404)
    for version, entry in enumerate(decode(row["doc"]).get("deliveries", []), 1):
        if entry["id"] != str(key):
            continue
        require(
            entry["brand"] == row["brand"] and entry["studio"] == row["studio"],
            missing,
            404,
        )
        path = core.DATA / "deliveries" / f"{key}.zip"
        require(path.is_file() and not path.is_symlink(), missing, 404)
        return FileResponse(
            path,
            filename=f"ppadeon-{job_id}-v{version}.zip",
            media_type="application/zip",
            headers=PRIVATE,
        )
    raise HTTPException(404, missing)
