"""Admin-only metadata and studio publication decisions."""

import os
import re
from datetime import datetime, timezone

from . import cloud, cuts
from .core import DEMO, check, is_qa, locked, positive_id, public, require, string


def review_enabled():
    return (
        os.getenv("PPA_ADMIN_OPS", "0" if DEMO or cloud.DEMO_POSTGRES else "1") == "1"
    )


def qa_login(row):
    if cloud.AWS or not is_qa(row) or not row["pw"]:
        return None
    studio = r"studio(0[1-9]|[1-3][0-9]|40)" if cloud.LOCAL_POSTGRES else r"studio(0[1-9]|1[0-9]|20)"
    patterns = {"studio": studio, "brand": r"brand(0[1-9]|10)"}
    prefix = patterns.get(row["role"])
    if prefix and re.fullmatch(prefix + r"@qa\.ppadeon\.example", row["email"] or ""):
        return row["email"]
    return None


def member_list(db, users):
    providers = {
        r["uid"]: r["provider"]
        for r in db.execute("SELECT uid,provider FROM social_accounts")
    }
    result = []
    for row in users:
        meta = dict(row)
        login = qa_login(row) if row["id"] not in providers else None
        result.append(
            dict(
                cuts.resolve(public(row), public=False),
                **({"qaLogin": login} if login else {}),
                provider=providers.get(row["id"], "email" if row["email"] else "demo"),
                joined=meta.get("joined_at"),
                lastLogin=meta.get("login_at"),
                review=meta.get("review_status", "approved"),
                version=meta.get("review_version", 0),
                reason=meta.get("review_reason", ""),
            )
        )
    return result


def audit(db, admin, message):
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    db.execute(
        "INSERT INTO logs(msg) VALUES(?)",
        (f"{at} · 관리자 #{admin['id']} · {message}",),
    )


def decide(db, admin, b):
    require(admin and admin["role"] == "admin" and review_enabled())
    uid = positive_id(b.get("id"))
    row = db.execute(
        locked("SELECT * FROM users WHERE id=? AND role='studio'"), (uid,)
    ).fetchone()
    check(
        row
        and row["review_status"] == "pending"
        and type(b.get("version")) is int
        and row["review_version"] == b["version"],
        "심사 대상이 변경되었습니다. 새로고침해 주세요.",
    )
    approved = b.get("decision") == "approved"
    check(approved or b.get("decision") == "returned")
    reason = "" if approved else string(b, "reason", 300)
    db.execute(
        "UPDATE users SET review_status=?, review_reason=? WHERE id=?",
        (b["decision"], reason, uid),
    )
    audit(
        db, admin, f"입점 #{uid} · " + ("승인" if approved else "보완 요청 · " + reason)
    )
    return {"ok": True}
