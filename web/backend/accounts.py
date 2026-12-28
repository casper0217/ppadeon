from datetime import datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from . import demo_catalog
from .auth import limit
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


@router.get("/api/state")
def state(res: Response, u=Depends(me), db=Depends(tx)):
    res.headers["Cache-Control"] = "no-store"
    people = [public(r) for r in db.execute("SELECT * FROM users")]
    studios = [
        r for r in people if r["role"] == "studio" and r["active"] and r.get("cover")
    ]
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
    data = dict(user=public(u) if u else None, studios=studios, jobs=[], demo=DEMO)
    if DEMO:
        data["demoStudios"] = [row[0] for row in demo_catalog.STUDIOS]
    if u:
        data["passwordEnabled"] = bool(u["pw"])
    if u and u["role"] == "studio":
        company = db.execute(
            "SELECT 1 FROM companies WHERE uid=?", (u["id"],)
        ).fetchone()
        data["profileOptions"] = {
            "specialties": SPECIALTIES,
            "units": PRICE_UNITS,
            "prices": demo_catalog.PRICES,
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
        data.update(
            users=people,
            inquiries=[
                dict(row)
                for row in db.execute(
                    "SELECT * FROM inquiries ORDER BY id DESC LIMIT 100"
                )
            ],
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
            dict(
                id=r["id"],
                status=decode(r["doc"])["status"],
                brand=r["brand"],
                studio=r["studio"],
            )
            for r in db.execute("SELECT * FROM jobs")
        ]
    elif u:
        data["jobs"] = [
            dict(id=r["id"], **decode(r["doc"]))
            for r in db.execute(
                "SELECT * FROM jobs WHERE brand=? OR studio=? ORDER BY id DESC",
                (u["id"], u["id"]),
            )
        ]
    return data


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
        check(studio and public(studio).get("cover"))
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
