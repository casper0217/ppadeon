"""스튜디오 페이지의 문의와 답변."""

from datetime import datetime

from fastapi import APIRouter, Depends, Response

from . import core, demo_catalog
from .core import check, is_qa, me, positive_id, public, require, string, tx

router = APIRouter()
STUDIO = "SELECT * FROM users WHERE id=? AND role='studio' AND active=1 AND review_status='approved'"


def masked(name):
    return name[:1] + "**"


def now():
    return f"{datetime.now():%Y.%m.%d}"


@router.get("/api/studios/{sid}")
def questions(sid: int, res: Response, u=Depends(me), db=Depends(tx)):
    """문의 목록. 비공개 문의 내용은 작성자와 해당 스튜디오만 볼 수 있다."""
    res.headers["Cache-Control"] = "no-store"
    studio = db.execute(STUDIO, (sid,)).fetchone()
    require(studio and public(studio).get("cover"), "스튜디오를 찾을 수 없습니다.", 404)
    uid = u["id"] if u else None
    found = []
    for r in db.execute(
        "SELECT questions.*,users.name FROM questions JOIN users ON users.id=brand WHERE studio=? ORDER BY questions.id DESC LIMIT 200",
        (sid,),
    ):
        visible = not r["private"] or uid in (sid, r["brand"])
        found.append(
            dict(
                id=r["id"],
                private=bool(r["private"]),
                body=r["body"] if visible else None,
                answer=r["answer"] if visible else None,
                answered=r["answer"] is not None,
                brand=masked(r["name"]),
                created=r["created"],
            )
        )
    if core.DEMO:
        found += demo_catalog.sample_questions(sid)
    # Only a consenting purchaser's public feedback is sent. Never expose the order.
    field = "doc->'feedback'" if core.cloud.postgres() else "json_extract(doc,'$.feedback')"
    reviews = []
    for row in db.execute(
        f"SELECT {field} AS rating FROM jobs WHERE studio=? AND {field} IS NOT NULL ORDER BY id DESC LIMIT 100",
        (sid,),
    ):
        rating = core.decode(row["rating"])
        reviews.append({k:rating[k] for k in ("date", "stars", "body")})
    reviews.sort(key=lambda r: r["date"], reverse=True)
    return dict(questions=found, reviews=reviews)


@router.post("/api/question")
def ask(b: dict, u=Depends(me), db=Depends(tx)):
    require(u and u["role"] == "brand" and u["active"])
    sid = positive_id(b.get("studio"))
    studio = db.execute(STUDIO, (sid,)).fetchone()
    check(studio and public(studio).get("cover"))
    require(is_qa(u) == is_qa(studio), "테스트 계정은 테스트 스튜디오에만 문의할 수 있습니다.")
    check(type(b.get("private")) is bool)
    waiting = db.execute(
        "SELECT COUNT(*) AS n FROM questions WHERE brand=? AND studio=? AND answer IS NULL",
        (u["id"], sid),
    ).fetchone()["n"]
    check(waiting < 5, "답변을 기다리는 문의가 5건 있습니다. 답변 후 다시 남겨 주세요.")
    db.execute(
        "INSERT INTO questions(studio,brand,private,body,created) VALUES(?,?,?,?,?)",
        (sid, u["id"], int(b["private"]), string(b, "body", 500), now()),
    )


@router.post("/api/answer")
def answer(b: dict, u=Depends(me), db=Depends(tx)):
    require(u and u["role"] == "studio" and u["active"])
    done = db.execute(
        "UPDATE questions SET answer=? WHERE id=? AND studio=? AND answer IS NULL RETURNING id",
        (string(b, "body", 1000), positive_id(b.get("id")), u["id"]),
    ).fetchone()
    check(done, "이미 답변했거나 찾을 수 없는 문의입니다.")
