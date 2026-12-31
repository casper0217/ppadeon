"""Studio publication decisions, admin metadata and local QA pairing."""

import os
import re
from datetime import datetime, timezone

from . import cloud, cuts
from .core import DEMO, check, decode, is_qa, locked, positive_id, public, require, string


def review_enabled():
    return (
        os.getenv("PPA_ADMIN_OPS", "0" if DEMO or cloud.DEMO_POSTGRES else "1") == "1"
    )


def qa_partner(user, rows):
    """Suggest the other team account. Only jobs confer project access."""
    if not (cloud.LOCAL_POSTGRES or cloud.internal_qa_login()) or not user or not is_qa(user) or not user["active"]:
        return None
    match = re.fullmatch(r"team-(brand|studio)(0[1-5])@qa\.ppadeon\.example", user["email"] or "")
    if not match or match[1] != user["role"]:
        return None
    role = "studio" if user["role"] == "brand" else "brand"
    email = f"team-{role}{match[2]}@qa.ppadeon.example"
    result = {"number": match[2]}
    peer = next((row for row in rows if row["email"] == email), None)
    if peer and peer["role"] == role and is_qa(peer) and peer["active"]:
        if role == "brand" or (peer["review_status"] == "approved" and public(peer).get("cover")):
            result["name"] = peer["name"]
            if role == "studio":
                result["id"] = peer["id"]
    return result


def qa_login(row):
    if cloud.AWS or not is_qa(row) or not row["pw"]:
        return None
    studio = r"studio(0[1-9]|[1-3][0-9]|4[0-6])" if cloud.LOCAL_POSTGRES else r"studio(0[1-9]|1[0-9]|20)"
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


def project_summary(row):
    """Expose only the administrative tracking fields, never messages or files."""
    job = decode(row["doc"])
    state = job["status"]
    quotes = job.get("quotes") or []
    confirmed = bool(quotes) and state not in {
        "견적 요청", "재견적 요청", "견적 검토", "철회", "거절",
    }
    due = quotes[-1].get("due") if confirmed else None
    if job.get("workflowVersion") == 2:
        due = job.get("confirmedSchedule", {}).get("due")
    if not isinstance(due, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", due):
        due = None
    return dict(id=row["id"], brand=row["brand"], studio=row["studio"],
                status=state, due=due)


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
