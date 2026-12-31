"""Open briefs and private proposals. Only the selected studio becomes a project party."""

import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request

from .core import (
    SPECIALTIES,
    check,
    cloud,
    decode,
    encode,
    is_qa,
    locked,
    me,
    number,
    positive_id,
    public,
    require,
    string,
    tx,
)
from .media_trace import request_trace
from .projects import request_details, schedule, update_job

router = APIRouter(prefix="/api/board")
viewer = Depends(me)
unit_of_work = Depends(tx)


def today():
    return datetime.now(timezone(timedelta(hours=9))).date().isoformat()


def eligible(u):
    return bool(
        u
        and u["role"] == "studio"
        and u["active"]
        and u["review_status"] == "approved"
        and public(u).get("cover")
    )


def must_be(u, role):
    require(u and u["role"] == role and u["active"])


def matching_post(db, post_id):
    # Serialize every bid change, closing and selection on the same post. SQLite
    # already holds BEGIN IMMEDIATE for writes. Never trust a client-side status.
    row = db.execute(
        locked("SELECT * FROM shoot_posts WHERE id=?"), (positive_id(post_id),)
    ).fetchone()
    require(row, "공개프로젝트를 찾을 수 없습니다.", 404)
    return row


def amount(data):
    total = number(data, "budget")
    check(total > 0, "총액은 1원 이상으로 입력해 주세요.")
    return total


def products(data):
    check("products" in data)
    details, _, _ = request_details(data)
    # Retain only validated fields. Public lists never expose SKU names or instructions.
    items = {}
    for cut in details:
        views = items.setdefault(cut["product"], {})
        views[cut["view"]] = cut["sequence"]
    return [
        {"name": name, "views": [{"label": k, "count": v} for k, v in views.items()]}
        for name, views in items.items()
    ]


def validate_brief(b):
    dates = schedule(b, ["deadline", "sample", "due"])
    check(
        today() <= dates["deadline"] < dates["sample"],
        "오늘부터 테스트 촬영 전날까지 지원 마감일을 정해 주세요.",
    )
    kind = string(b, "kind", 32)
    check(kind in SPECIALTIES)
    return dict(
        title=string(b, "title", 80),
        kind=kind,
        budget=amount(b),
        products=products(b),
        criteria=string(b, "criteria", 1500),
        returnItem=b.get("returnItem") is True,
        **dates,
    )


@router.post("/{post_id}/edit")
def edit(post_id: int, b: dict, u=viewer, db=unit_of_work):
    must_be(u, "brand")
    post = matching_post(db, post_id)
    require(post["brand"] == u["id"])
    require(
        not post["job_id"] and not post["cancelled"] and post["deadline"] >= today(),
        "모집이 끝난 공개프로젝트입니다.",
        409,
    )
    require(
        not db.execute(
            "SELECT 1 FROM shoot_bids WHERE post_id=?", (post_id,)
        ).fetchone(),
        "지원자가 있어 조건을 변경할 수 없습니다.",
        409,
    )
    version = decode(post["brief"]).get("revision", 0)
    require(
        b.get("revision") == version, "공개프로젝트가 변경됐습니다. 다시 확인해 주세요.", 409
    )
    brief = dict(validate_brief(b), revision=version + 1)
    db.execute(
        "UPDATE shoot_posts SET deadline=?,brief=? WHERE id=?",
        (brief["deadline"], encode(brief), post_id),
    )
    return post_id


@router.post("")
def publish(b: dict, u=viewer, db=unit_of_work):
    must_be(u, "brand")
    token = string(b, "requestId", 32)
    check(re.fullmatch("[0-9a-f]{32}", token))
    brief = validate_brief(b)
    row = db.execute(
        """INSERT INTO shoot_posts(brand,request_key,deadline,brief) VALUES(?,?,?,?)
           ON CONFLICT(brand,request_key) DO NOTHING RETURNING id""",
        (u["id"], token, brief["deadline"], encode(brief)),
    ).fetchone()
    if not row:
        row = db.execute(
            "SELECT id,brief FROM shoot_posts WHERE brand=? AND request_key=?",
            (u["id"], token),
        ).fetchone()
        require(
            decode(row["brief"]) == brief,
            "이미 등록한 공개프로젝트입니다. 내 공개프로젝트를 확인하세요.",
            409,
        )
    return row["id"]


@router.get("")
def browse(
    view: Literal["open", "mine", "applied"] = "open",
    post: int = 0,
    u=viewer,
    db=unit_of_work,
):
    owner = view == "mine"
    applicant = view == "applied"
    if owner:
        must_be(u, "brand")
    elif applicant or u:
        must_be(u, "studio")
    uid = u["id"] if u else 0
    can_bid = eligible(u)
    day = today()
    where, args = [], [uid, uid]
    if post:
        where.append("p.id=?")
        args.append(positive_id(post))
    if owner:
        where.append("p.brand=?")
        args.append(uid)
    elif applicant:
        where.append("mine.id IS NOT NULL")
    else:
        where.append(
            "p.cancelled=0 AND p.job_id IS NULL AND p.deadline>=? AND author.active=1"
        )
        args.append(day)
        if u or cloud.CLOUD:
            where.append("author.is_qa=?")
            args.append(int(is_qa(u)) if u else 0)
    rows = db.execute(
        """SELECT p.*, author.is_qa, author.active, j.studio AS winner,
                  CASE WHEN p.brand=? THEN (SELECT count(*) FROM shoot_bids b WHERE b.post_id=p.id) END AS total,
                  mine.id AS my_id, mine.proposal AS my_offer
           FROM shoot_posts p JOIN users author ON author.id=p.brand
           LEFT JOIN jobs j ON j.id=p.job_id
           LEFT JOIN shoot_bids mine ON mine.post_id=p.id AND mine.studio=?
           WHERE """
        + " AND ".join(where)
        + " ORDER BY p.id DESC",
        tuple(args),
    ).fetchall()
    result = []
    for row in rows:
        brief = decode(row["brief"])
        won = row["winner"] == uid
        status = (
            "취소"
            if row["cancelled"]
            else ("선정 완료" if owner or won else "미선정")
            if row["job_id"]
            else "모집 마감"
            if row["deadline"] < day or not row["active"]
            else "모집 중"
        )
        item = {
            k: brief[k]
            for k in ("title", "kind", "deadline", "budget", "sample", "due")
        }
        item.update(
            id=row["id"],
            status=status,
            isQA=bool(row["is_qa"]),
            quantity=len(brief["products"]),
            cuts=sum(v["count"] for p in brief["products"] for v in p["views"]),
        )
        if post and (owner or can_bid):
            item.update(brief)
        if owner or won:
            item["job"] = row["job_id"]
        if owner:
            item["chosenStudio"] = row["winner"]
            if post:
                item["offers"] = [
                    dict(id=r["id"], studio=r["studio"], **decode(r["proposal"]))
                    for r in db.execute(
                        "SELECT id,studio,proposal FROM shoot_bids WHERE post_id=? ORDER BY id",
                        (post,),
                    )
                ]
            else:
                item["count"] = row["total"]
        elif row["my_id"]:
            item["mine"] = dict(id=row["my_id"], **decode(row["my_offer"]))
        result.append(item)
    if post:
        require(result, "공개프로젝트가 마감되었거나 접근할 수 없습니다.", 404)
    return {"items": result, "canBid": can_bid, "today": day}


@router.post("/{post_id}/apply")
def apply(post_id: int, b: dict, u=viewer, db=unit_of_work):
    require(eligible(u), "입점 승인과 공개 포트폴리오가 필요합니다.")
    row = matching_post(db, post_id)
    author = db.execute(
        "SELECT is_qa,active FROM users WHERE id=?", (row["brand"],)
    ).fetchone()
    require(author["active"] and is_qa(u) == is_qa(author))
    require(
        not row["job_id"] and not row["cancelled"] and row["deadline"] >= today(),
        "모집이 종료된 공개프로젝트입니다.",
        409,
    )
    require(
        b.get("revision", 0) == decode(row["brief"]).get("revision", 0),
        "브랜드가 공개프로젝트 조건을 변경했습니다. 새로고침 후 확인해 주세요.",
        409,
    )
    dates = schedule(b, ["sample", "due"])
    check(
        dates["sample"] > row["deadline"], "마감일 이후의 테스트 촬영일을 선택하세요."
    )
    proposal = dict(budget=amount(b), scope=string(b, "scope", 800), **dates)
    # Replace under the same post lock. A stale selection cannot accept new terms.
    if "replace" in b:
        removed = db.execute(
            "DELETE FROM shoot_bids WHERE id=? AND post_id=? AND studio=? RETURNING id",
            (positive_id(b["replace"]), post_id, u["id"]),
        ).fetchone()
        require(removed, "이미 변경된 지원입니다. 다시 확인해 주세요.", 409)
    added = db.execute(
        """INSERT INTO shoot_bids(post_id,studio,proposal) VALUES (?,?,?)
           ON CONFLICT(post_id,studio) DO NOTHING RETURNING id""",
        (post_id, u["id"], encode(proposal)),
    ).fetchone()
    require(added, "이미 지원한 공개프로젝트입니다. 지원 내역을 확인하세요.", 409)
    return added["id"]


@router.post("/{post_id}/withdraw")
def withdraw(post_id: int, b: dict, u=viewer, db=unit_of_work):
    must_be(u, "studio")
    row = matching_post(db, post_id)
    require(
        not row["job_id"] and not row["cancelled"] and row["deadline"] >= today(),
        "모집 중에만 지원을 취소할 수 있습니다.",
        409,
    )
    deleted = db.execute(
        "DELETE FROM shoot_bids WHERE id=? AND post_id=? AND studio=? RETURNING id",
        (positive_id(b.get("bid")), post_id, u["id"]),
    ).fetchone()
    require(deleted)
    return True


@router.post("/{post_id}/cancel")
def cancel(post_id: int, u=viewer, db=unit_of_work):
    must_be(u, "brand")
    post = matching_post(db, post_id)
    require(post["brand"] == u["id"])
    require(not post["job_id"], "선정한 공개프로젝트는 취소할 수 없습니다.", 409)
    db.execute("UPDATE shoot_posts SET cancelled=1 WHERE id=?", (post_id,))
    return True


@router.post("/{post_id}/select")
def select(post_id: int, b: dict, req: Request, u=viewer, db=unit_of_work):
    must_be(u, "brand")
    post = matching_post(db, post_id)
    require(post["brand"] == u["id"])
    offer = db.execute(
        "SELECT * FROM shoot_bids WHERE id=? AND post_id=?",
        (positive_id(b.get("bid")), post_id),
    ).fetchone()
    require(offer and not post["cancelled"], "더 이상 유효한 지원이 아닙니다.", 409)
    if post["job_id"]:
        job = db.execute(
            "SELECT studio FROM jobs WHERE id=?", (post["job_id"],)
        ).fetchone()
        require(
            job["studio"] == offer["studio"],
            "다른 지원자가 이미 선정되었습니다.",
            409,
        )
        return post["job_id"]
    brief, proposal = decode(post["brief"]), decode(offer["proposal"])
    check(
        min(proposal["sample"], brief["sample"]) >= today(),
        "테스트 촬영일이 지났습니다. 새 일정으로 공개프로젝트를 등록하세요.",
    )
    # Keep the proposal as a reference, not a confirmed price or schedule.
    job_id = update_job(
        dict(brief, action="new", studio=offer["studio"]),
        u,
        db,
        request_trace(req, "project_create"),
        selected_bid=dict(post=post_id, kind=brief["kind"], **proposal),
    )
    db.execute("UPDATE shoot_posts SET job_id=? WHERE id=?", (job_id, post_id))
    return job_id
