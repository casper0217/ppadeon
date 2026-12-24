import json
import secrets
from io import BytesIO

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps

from . import core
from .core import (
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
            and json.loads(owned["doc"])["status"]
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
            doc = json.loads(row["doc"])
            submitted = any(
                it.get("photo") == "/api/photo/" + key
                for group in [doc["samples"], *doc["files"]]
                for it in group
            )
    require(f and (f["public"] or u and (u["id"] == f["owner"] or submitted)))
    return FileResponse(
        core.DATA / key,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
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
    info = dict(
        cover=cover,
        gallery=gallery,
        city=string(b, "city", 40),
        category=string(b, "category", 20),
        price=number(b, "price"),
        bio=string(b, "bio"),
    )
    db.execute("UPDATE photos SET public=0 WHERE owner=? AND job=0", (u["id"],))
    db.executemany(
        "UPDATE photos SET public=1 WHERE id=? AND owner=? AND job=0",
        [(p[11:], u["id"]) for p in paths if p.startswith("/api/photo/")],
    )
    db.execute("UPDATE users SET profile=? WHERE id=?", (encode(info), u["id"]))
