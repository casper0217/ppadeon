from datetime import datetime
import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, SecretStr

from . import cloud, cuts, demo_catalog, new_studios, operations
from .auth import limit, throttle, verify
from .core import (
    DEMO,
    MAX_CUTS,
    PRICE_UNITS,
    SPECIALTIES,
    check,
    decode,
    locked,
    me,
    positive_id,
    public,
    require,
    string,
    tx,
)

router = APIRouter()
QA_LOGINS = Path("/etc/ppadeon-qa/logins.json")


class QAReauth(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=128)


@router.post("/api/admin/qa-login/{uid}")
def show_qa_login(uid: int, b: QAReauth, req: Request, u=Depends(me), db=Depends(tx)):
    require(u and u["role"] == "admin" and u["active"] and u["pw"])
    local = cloud.LOCAL_POSTGRES and req.client and req.client.host == "127.0.0.1" and req.url.hostname == "127.0.0.1"
    require(not cloud.AWS and (cloud.CLOUD or local))
    # A separate committed rate limit also counts failed reauthentication attempts.
    throttle(req, f"qa-login:{u['id']}")
    require(verify(u, b.password.get_secret_value()), "관리자 비밀번호를 확인해 주세요.")
    target = db.execute(
        "SELECT * FROM users WHERE id=? AND active=1 AND is_qa=1 "
        "AND NOT EXISTS (SELECT 1 FROM social_accounts WHERE uid=users.id)",
        (uid,),
    ).fetchone()
    email = target and operations.qa_login(target)
    require(email, "활성 QA 이메일 계정만 조회할 수 있습니다.")
    if local:
        from .local_login import windows_password
        password = windows_password(email)
    else:
        try:
            entries = json.loads(QA_LOGINS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            entries = None
        password = entries.get(email) if isinstance(entries, dict) else None
    require(isinstance(password, str) and password and verify(target, password),
            "저장된 QA 로그인 정보를 확인할 수 없습니다.", 409)
    operations.audit(db, u, f"QA 로그인 정보 조회 · 회원 #{uid}")
    return {"password": password}


@router.get("/api/state")
def state(res: Response, u=Depends(me), db=Depends(tx)):
    res.headers["Cache-Control"] = "no-store"
    rows = list(db.execute("SELECT * FROM users"))
    people = [public(r) for r in rows if dict(r).get("review_status", "approved") == "approved"]
    pairs = [
        (r, cuts.resolve(r)) for r in people if r["role"] == "studio" and r["active"]
    ]
    # 컷 종류가 확인된 사진이 한 장도 없으면 공개하지 않는다.
    pairs = [(r, shown) for r, shown in pairs if shown.get("cover")]
    new_studios.mark(pairs)
    studios = [shown for _, shown in pairs]
    counts = {
        r["studio"]: r["n"]
        for r in db.execute(
            "SELECT studio,COUNT(*) AS n FROM bookmarks GROUP BY studio"
        )
    }
    for r in studios:
        r["savedCount"] = counts.get(r["id"], 0)
        if DEMO:
            r["savedCount"] += demo_catalog.sample_saves(r["id"])
    data = dict(
        user=cuts.resolve(public(u), public=False) if u else None,
        studios=studios,
        jobs=[],
        demo=DEMO,
        localQA=cloud.LOCAL_POSTGRES,
    )
    if partner := operations.qa_partner(u, rows):
        data["qaPartner"] = partner
    if u and u["role"] in ("studio", "brand"):
        data["messagesEnabled"] = bool(u["active"]) and not cloud.DEMO_POSTGRES
        data["deliveryEnabled"] = cloud.delivery_enabled()
        data["localDelivery"] = data["deliveryEnabled"]  # Older cached web bundles.
    if DEMO:
        data["demoStudios"] = [row[0] for row in demo_catalog.STUDIOS]
    if u:
        data["passwordEnabled"] = bool(u["pw"])
    if u and u["role"] == "studio":
        company = db.execute(
            "SELECT 1 FROM companies WHERE uid=?", (u["id"],)
        ).fetchone()
        data["profileOptions"] = {
            "reviewEnabled": operations.review_enabled(),
            "review": dict(u).get("review_status"),
            "reason": dict(u).get("review_reason"),
            "specialties": SPECIALTIES,
            "units": PRICE_UNITS,
            "prices": demo_catalog.STARTING_PRICES,
            "maxCuts": MAX_CUTS,
            "activityName": u["name"]
            if not company or data["user"].get("services")
            else "",
        }
    if u and u["role"] == "brand":
        data["saved"] = [
            r["studio"]
            for r in db.execute("SELECT studio FROM bookmarks WHERE uid=?", (u["id"],))
        ]
    if u and u["role"] == "admin":
        inquiries = [
            dict(row)
            for row in db.execute("SELECT * FROM inquiries ORDER BY id DESC LIMIT 100")
        ]
        if os.getenv("PPA_SUPPORT_SUPABASE_TEST") == "1":
            require(os.getenv("PPA_DEMO") == "1" and not os.getenv("PPA_CLOUD"),
                    "Supabase 문의 테스트는 로컬 데모에서만 사용할 수 있습니다.", 503)
            import psycopg
            from psycopg.rows import dict_row
            from .chatbot import _setting

            try:
                with psycopg.connect(_setting("PPA_DATABASE_URL"), connect_timeout=10,
                                     sslmode="require", row_factory=dict_row) as conn:
                    for row in conn.execute(
                        "SELECT id, company, email, message, created FROM ppadeon_chatbot_test.inquiries ORDER BY id DESC LIMIT 100"
                    ):
                        inquiries.append({**row, "id": f"supabase-{row['id']}", "created": row["created"].isoformat()})
            except psycopg.Error:
                require(False, "Supabase 문의를 불러오지 못했습니다.", 503)
            inquiries.sort(key=lambda item: str(item["created"]), reverse=True)
            inquiries = inquiries[:100]
        data.update(
            users=operations.member_list(db, rows),
            inquiries=inquiries,
            companies={
                row["uid"]: dict(row)
                for row in db.execute(
                    "SELECT uid,industry,size,overseas FROM companies"
                )
            },
            logs=[
                r["msg"]
                for r in db.execute("SELECT msg FROM logs ORDER BY id DESC LIMIT 100")
            ],
        )
        data["summary"] = [
            operations.project_summary(r)
            for r in db.execute("SELECT id,brand,studio,doc FROM jobs ORDER BY id DESC")
        ]
    elif u:
        for row in db.execute(
            "SELECT * FROM jobs WHERE brand=? OR studio=? ORDER BY id DESC",
            (u["id"], u["id"]),
        ):
            doc = decode(row["doc"])
            doc.pop("creationRequestId", None)
            doc.pop("creationDigest", None)
            if doc.get("deliveries"):
                doc["deliveries"] = [
                    entry for entry in doc["deliveries"]
                    if entry["studio"] == row["studio"] and entry["brand"] == row["brand"]
                    and u["role"] in ("brand", "studio") and row[u["role"]] == u["id"]
                ]
            data["jobs"].append(dict(id=row["id"], **doc))
    return data


@router.post("/api/admin/review")
def review(b: dict, u=Depends(me), db=Depends(tx)):
    return operations.decide(db, u, b)


@router.post("/api/toggle")
def toggle(b: dict, u=Depends(me), db=Depends(tx)):
    require(u and u["role"] == "admin")
    target = db.execute(
        locked("SELECT * FROM users WHERE id=? AND role!='admin'"),
        (positive_id(b.get("id")),),
    ).fetchone()
    require(target)
    check(
        target["active"] == b.get("active"), "상태가 변경되었습니다. 새로고침해 주세요."
    )
    db.execute("UPDATE users SET active=1-active WHERE id=?", (b["id"],))
    action = "중지" if target["active"] else "복구"
    db.execute(
        "INSERT INTO logs(msg) VALUES(?)",
        (
            f"{datetime.now():%m.%d %H:%M} · {u['name']} → {target['name']} #{target['id']} · {action} · {string(b, 'reason')}",
        ),
    )


@router.post("/api/bookmark")
def bookmark(b: dict, u=Depends(me), db=Depends(tx)):
    require(u and u["role"] == "brand")
    sid = positive_id(b.get("id"))
    check(type(b.get("saved")) is bool)
    if b["saved"]:
        studio = db.execute(
            "SELECT * FROM users WHERE id=? AND role='studio' AND active=1", (sid,)
        ).fetchone()
        check(studio and dict(studio).get("review_status","approved") == "approved" and public(studio).get("cover"))
        db.execute(
            "INSERT INTO bookmarks VALUES(?,?) ON CONFLICT(uid,studio) DO NOTHING",
            (u["id"], sid),
        )
    else:
        db.execute("DELETE FROM bookmarks WHERE uid=? AND studio=?", (u["id"], sid))


class Inquiry(BaseModel):
    company: str = Field(min_length=1, max_length=40)
    email: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    message: str = Field(min_length=1, max_length=1500)
    agree: bool


@router.post("/api/inquiries", dependencies=[Depends(limit)])
def inquire(b: Inquiry, db=Depends(tx)):
    check(b.company.strip() and b.message.strip() and b.agree)
    db.execute(
        "INSERT INTO inquiries(company,email,message) VALUES(?,?,?)",
        (b.company.strip(), b.email, b.message.strip()),
    )
    return {"ok": True}
