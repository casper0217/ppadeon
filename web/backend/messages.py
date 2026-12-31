"""Private two-party conversations. No transcript is embedded in job documents."""

import re
import time
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from pydantic import BaseModel, ConfigDict, Field

from . import cloud, core, media, storage
from .core import check, locked, me, positive_id, require, tx

router = APIRouter()
PAGE = 50
# An internal line header keeps existing text-only records and backups readable.
IMAGE = "ppadeon:image:v1:"
IMAGE_HEADER = re.compile(re.escape(IMAGE) + r"([0-9a-f]{36}\.jpg)\n")


def display_body(body):
    header = IMAGE_HEADER.match(body)
    if header:
        return {"text": body[header.end() :], "image": True}
    return {"text": body}


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requestId: UUID
    text: str = Field(min_length=1, max_length=2000)


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    through: int = Field(gt=0, le=2**53 - 1, strict=True)


def member(response: Response, account: int, u=Depends(me)):
    response.headers["Cache-Control"] = "private, no-store"
    require(
        not cloud.DEMO_POSTGRES
        and u
        and u["active"]
        and u["role"] in ("brand", "studio")
    )
    # Another tab may have replaced the session while the composer was open.
    require(account == u["id"], "계정이 변경되었습니다. 화면을 새로고침하세요.", 409)
    return u


def participant(db, u, job_id, *, writing=False):
    sql = "SELECT brand,studio FROM jobs WHERE id=?"
    job = db.execute(locked(sql) if writing else sql, (positive_id(job_id),)).fetchone()
    require(job and job[u["role"]] == u["id"], "대화를 찾을 수 없습니다.", 404)


@router.get("/api/messages/unread")
def unread(u=Depends(member), db=Depends(tx)):
    column = "brand" if u["role"] == "brand" else "studio"
    rows = db.execute(
        f"""SELECT m.job_id, count(*) AS n FROM project_messages m
            JOIN jobs j ON j.id=m.job_id WHERE j.{column}=? AND m.sender<>?
            AND m.seen=0 GROUP BY m.job_id""",
        (u["id"], u["id"]),
    )
    return {str(r["job_id"]): r["n"] for r in rows}


@router.get("/api/jobs/{job_id}/messages")
def history(
    job_id: int,
    before: int | None = Query(None, gt=0, le=2**53 - 1),
    u=Depends(member),
    db=Depends(tx),
):
    participant(db, u, job_id)
    rows = db.execute(
        """SELECT id,body,sender,sent_at,seen FROM project_messages
           WHERE job_id=? AND id<? ORDER BY id DESC LIMIT ?""",
        (job_id, before or 2**63 - 1, PAGE + 1),
    ).fetchall()
    return {
        "more": len(rows) > PAGE,
        "items": [
            dict(
                id=r["id"],
                **display_body(r["body"]),
                mine=r["sender"] == u["id"],
                sentAt=r["sent_at"],
                seen=bool(r["seen"]),
            )
            for r in reversed(rows[:PAGE])
        ],
    }


@router.post("/api/jobs/{job_id}/messages")
def send(job_id: int, payload: Message, u=Depends(member), db=Depends(tx)):
    text = payload.text.strip()
    check(text and "\x00" not in text, "메시지 내용을 확인하세요.")
    check(not text.startswith(IMAGE), "예약된 메시지 형식입니다.")
    participant(db, u, job_id, writing=True)
    return record(db, job_id, u, payload.requestId, text)


def record(db, job_id, u, request_id, text):
    key = (job_id, u["id"], str(request_id))
    existing = db.execute(
        "SELECT id,body FROM project_messages WHERE job_id=? AND sender=? AND request_id=?",
        key,
    ).fetchone()
    if existing:
        require(existing["body"] == text, "이미 사용된 전송 번호입니다.", 409)
        return {"id": existing["id"]}
    now = time.time()
    recent = db.execute(
        "SELECT count(*) AS n FROM project_messages WHERE sender=? AND sent_at>?",
        (u["id"], now - 60),
    ).fetchone()
    require(recent["n"] < 60, "메시지가 너무 많습니다. 잠시 후 다시 시도하세요.", 429)
    row = db.execute(
        """INSERT INTO project_messages(job_id,sender,request_id,body,sent_at)
           VALUES(?,?,?,?,?) RETURNING id""",
        (*key, text, now),
    ).fetchone()
    return {"id": row["id"]}


@router.post("/api/jobs/{job_id}/messages/image")
def send_image(
    job_id: int,
    req: Request,
    account: int,
    response: Response,
    file: UploadFile,
    requestId: Annotated[UUID, Form()],
    text: Annotated[str, Form(max_length=1900)] = "",
):
    check("\x00" not in text)
    stored = inserted = False
    try:
        with core.write_transaction(req) as db:
            u = member(response, account, me(req, db))
            participant(db, u, job_id, writing=True)
            raw, _ = media.validated_photo(
                file, core.PROJECT_PHOTO_BYTES, clean_copy=True
            )
            digest = sha256(raw).hexdigest()
            seed = f"chat:{job_id}:{u['id']}:{requestId}:{digest}"
            key = sha256(seed.encode()).hexdigest()[:36] + ".jpg"
            result = record(db, job_id, u, requestId, IMAGE + key + "\n" + text.strip())
            media.lock_upload(db, key)
            if db.execute(
                "SELECT 1 FROM photos WHERE id=? AND job=? AND owner=?",
                (key, job_id, u["id"]),
            ).fetchone():
                return result
            if cloud.remote_storage():
                storage.put_or_reuse(key, raw)
                stored = True
            else:
                with (core.DATA / key).open("xb") as output:
                    stored = True
                    output.write(raw)
            db.execute(
                "INSERT INTO photos(id,owner,job,public,content_digest) VALUES(?,?,?,0,?)",
                (key, u["id"], job_id, digest),
            )
            inserted = True
    except Exception as exc:
        if stored and media.recover_upload(req, key, inserted) == "commit_confirmed":
            return result
        if isinstance(exc, OSError):
            raise HTTPException(
                503, "사진을 저장하지 못했습니다. 다시 시도하세요."
            ) from None
        raise
    return result


@router.get("/api/jobs/{job_id}/messages/{message_id}/image")
def read_image(job_id: int, message_id: int, u=Depends(member), db=Depends(tx)):
    participant(db, u, job_id)
    row = db.execute(
        "SELECT sender,body FROM project_messages WHERE job_id=? AND id=?",
        (job_id, positive_id(message_id)),
    ).fetchone()
    header = row and IMAGE_HEADER.match(row["body"])
    require(
        header
        and db.execute(
            "SELECT 1 FROM photos WHERE id=? AND job=? AND owner=? AND public=0",
            (header[1], job_id, row["sender"]),
        ).fetchone(),
        "사진을 찾을 수 없습니다.",
        404,
    )
    return media.photo_response(header[1])


@router.post("/api/jobs/{job_id}/messages/read")
def mark_read(job_id: int, payload: Receipt, u=Depends(member), db=Depends(tx)):
    participant(db, u, job_id)
    db.execute(
        """UPDATE project_messages SET seen=1
           WHERE job_id=? AND sender<>? AND seen=0 AND id<=?""",
        (job_id, u["id"], payload.through),
    )
    return {"ok": True}
