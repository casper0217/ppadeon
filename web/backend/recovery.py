"""Optional email password recovery. Sessions prefixed with 'recovery:' cannot be login cookies."""

import hashlib
import logging
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, ConfigDict, Field

from .auth import throttle
from .core import check, cloud, hasher, is_qa, locked, require, write_transaction

router = APIRouter(prefix="/api/password")
TTL = 600


class Address(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(
        max_length=200, pattern=r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
    )


class Confirmation(Address):
    code: str = Field(min_length=32, max_length=32)
    password: str = Field(min_length=12, max_length=128)


def configured():
    return all(os.getenv("PPA_SMTP_" + k) for k in ("HOST", "FROM", "USER", "PASSWORD"))


def deliver(email: str, code: str | None):
    try:
        message = EmailMessage()
        message["From"] = os.environ["PPA_SMTP_FROM"]
        message["To"] = email
        message["Subject"] = (
            "[빠던] 비밀번호 재설정" if code else "[빠던] 비밀번호 변경 완료"
        )
        message.set_content(
            f"아래 코드를 10분 이내에 입력하세요.\n\n{code}\n\n직접 요청하지 않았다면 무시하세요."
            if code
            else "비밀번호를 변경해 기존 로그인이 모두 종료됐습니다. 직접 변경하지 않았다면 운영자에게 문의하세요."
        )
        with smtplib.SMTP_SSL(
            os.environ["PPA_SMTP_HOST"],
            int(os.getenv("PPA_SMTP_PORT") or 465),
            timeout=10,
            context=ssl.create_default_context(),
        ) as smtp:
            smtp.login(os.environ["PPA_SMTP_USER"], os.environ["PPA_SMTP_PASSWORD"])
            smtp.send_message(message)
    except (OSError, ValueError, smtplib.SMTPException):
        logging.getLogger(__name__).warning(
            "Password recovery mail could not be delivered"
        )


def token(code):
    return "recovery:" + hashlib.sha256(code.encode()).hexdigest()


def account(db, email):
    user = db.execute(locked("SELECT * FROM users WHERE email=?"), (email,)).fetchone()
    if (
        user
        and user["active"]
        and user["pw"]
        and user["role"] in ("brand", "studio")
        and not email.endswith("@qa.ppadeon.example")
        and not (cloud.AWS and is_qa(user))
    ):
        return user


@router.post("/request")
def request_code(req: Request, b: Address, background: BackgroundTasks):
    require(configured(), "비밀번호 재설정 메일 서버가 설정되지 않았습니다.", 503)
    email = b.email.lower()
    throttle(req, "send:" + email, maximum=3, recovery=True)
    code = secrets.token_urlsafe(24)
    with write_transaction(req) as db:
        user = account(db, email)
        if user:
            db.execute(
                "DELETE FROM sessions WHERE uid=? AND token LIKE ?",
                (user["id"], "recovery:%"),
            )
            db.execute(
                "INSERT INTO sessions(token,uid,expires) VALUES(?,?,?)",
                (token(code), user["id"], time.time() + TTL),
            )
    if user:
        background.add_task(deliver, email, code)
    return {"ok": True}


@router.post("/reset")
def reset(req: Request, b: Confirmation, background: BackgroundTasks):
    require(configured(), "비밀번호 재설정 메일 서버가 설정되지 않았습니다.", 503)
    email = b.email.lower()
    throttle(req, "verify:" + email, recovery=True)
    check(len(b.password.strip()) >= 12, "비밀번호를 12자 이상 입력하세요.")
    with write_transaction(req) as db:
        user = account(db, email)
        consumed = (
            user
            and db.execute(
                "DELETE FROM sessions WHERE uid=? AND token=? AND expires>? RETURNING uid",
                (user["id"], token(b.code), time.time()),
            ).fetchone()
        )
        check(consumed, "코드가 일치하지 않거나 만료되었습니다. 다시 요청하세요.")
        db.execute(
            "UPDATE users SET pw=?,salt='' WHERE id=?",
            (hasher.hash(b.password), user["id"]),
        )
        db.execute("DELETE FROM sessions WHERE uid=?", (user["id"],))
    background.add_task(deliver, email, None)
    return {"ok": True}
