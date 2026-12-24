import secrets
from datetime import date, datetime

from fastapi import APIRouter, Depends

from .core import (
    check,
    decode,
    encode,
    locked,
    me,
    number,
    positive_id,
    public,
    require,
    string,
    tx,
)
from .media import asset

router = APIRouter()


def schedule(b, keys):
    try:
        ds = [date.fromisoformat(b[k]) for k in keys]
    except (TypeError, ValueError, KeyError):
        check(False, "일정을 입력해 주세요.")
    check(
        ds == sorted(ds) and ds[0] >= date.today(),
        "오늘 이후 날짜를 일정 순서에 맞춰 입력해 주세요.",
    )
    return dict(zip(keys, map(str, ds)))


@router.post("/api/job")
def job(b: dict, u=Depends(me), db=Depends(tx)):
    require(u)
    action = b.get("action")
    if action == "new":
        require(u["role"] == "brand")
        studio = db.execute(
            "SELECT * FROM users WHERE id=? AND role='studio' AND active=1",
            (positive_id(b.get("studio")),),
        ).fetchone()
        check(
            studio and public(studio).get("cover"),
            "현재 의뢰할 수 없는 스튜디오입니다.",
        )
        details = []
        if "products" in b:
            products = b["products"]
            check(isinstance(products, list) and 1 <= len(products) <= 30)
            names = set()
            for product in products:
                check(isinstance(product, dict))
                name = string(product, "name", 60)
                check(
                    name.casefold() not in names,
                    "색상이나 품번으로 제품을 구분해 주세요.",
                )
                names.add(name.casefold())
                views = product.get("views")
                check(isinstance(views, list) and 1 <= len(views) <= 30)
                labels = set()
                product_id = secrets.token_hex(8)
                for view in views:
                    check(isinstance(view, dict))
                    label = string(view, "label", 32)
                    check(
                        label.casefold() not in labels,
                        "같은 촬영 유형은 수량으로 지정하세요.",
                    )
                    labels.add(label.casefold())
                    count = view.get("count")
                    check(
                        type(count) is int
                        and 1 <= count <= 30
                        and len(details) + count <= 30,
                        "한 의뢰에 최대 30컷까지 요청할 수 있습니다.",
                    )
                    for sequence in range(1, count + 1):
                        details.append(
                            dict(
                                id=secrets.token_hex(8),
                                productId=product_id,
                                product=name,
                                view=label,
                                sequence=sequence,
                            )
                        )
            cuts = [f"{d['product']} · {d['view']} {d['sequence']}" for d in details]
        else:
            cuts = [
                c.strip()
                for c in string(b, "cuts").replace("\n", ",").split(",")
                if c.strip()
            ]
        check(
            0 < len(cuts) <= 30 and len(set(cuts)) == len(cuts),
            "중복 없이 1~30개의 필수 컷을 입력해 주세요.",
        )
        j = dict(
            title=string(b, "title", 80),
            cutDetails=details,
            criteria=string(b, "criteria", 1500),
            cuts=cuts,
            budget=string(b, "budget", 50),
            studio=studio["name"],
            sid=studio["id"],
            returnState="반환 대기" if b.get("returnItem") else "반환 불필요",
            brand=u["name"],
            quotes=[],
            samples=[],
            files=[[] for c in cuts],
            **schedule(b, ["sample", "shoot", "due"]),
            events=[],
        )
        id = db.execute(
            "INSERT INTO jobs(brand,studio,doc) VALUES(?,?,'{}') RETURNING id",
            (u["id"], studio["id"]),
        ).fetchone()["id"]
        status = "견적 요청"
    else:
        id = positive_id(b.get("id"))
        row = db.execute(
            locked("SELECT * FROM jobs WHERE id=? AND (studio=? OR brand=?)"),
            (id, u["id"], u["id"]),
        ).fetchone()
        require(row)
        j = decode(row["doc"])
        status = j["status"]
        check(
            len(j["events"]) == b.get("version"),
            "다른 작업이 저장되었습니다. 화면을 새로고침해 주세요.",
        )

        def allow(role, *states):
            require(role == u["role"] and status in states)

        if action in ["return", "confirmReturn"]:
            allow("studio" if action == "return" else "brand", "완료")
            check(
                j.get("returnState")
                == ("반환 대기" if action == "return" else "반환 발송")
            )
            j["returnState"] = "반환 발송" if action == "return" else "반환 완료"
        elif action in ["quote", "decline"]:
            allow("studio", "견적 요청", "재견적 요청")
            require(u["active"], "구독이 중지되었습니다.")
            status = "거절"
            if action == "quote":
                q = schedule(b, ["valid", "arrival", "sample", "reply", "shoot", "due"])
                q.update(
                    {
                        k: number(b, k)
                        for k in ["testCost", "mainCost", "editCost", "otherCost"]
                    }
                )
                q["terms"] = string(b, "terms")
                j["quotes"].append(q)
                status = "견적 검토"
        elif action in ["change", "approve", "cancel"]:
            allow("brand", "견적 검토", "견적 요청", "재견적 요청")
            if action != "cancel":
                check(status == "견적 검토")
            if action == "approve":
                check(
                    j["quotes"][-1]["valid"] >= str(date.today()),
                    "만료된 견적입니다. 변경을 요청해 주세요.",
                )
                require(
                    db.execute(
                        "SELECT active FROM users WHERE id=?", (row["studio"],)
                    ).fetchone()["active"]
                )
            status = dict(
                change="재견적 요청", approve="제품 전달 대기", cancel="철회"
            )[action]
        elif action == "send":
            allow("brand", "제품 전달 대기")
            status = "제품 수령 대기"
        elif action == "receive":
            allow("studio", "제품 수령 대기")
            status = "샘플 촬영"
        elif action == "sample":
            allow("studio", "샘플 촬영", "샘플 수정")
            j["samples"].append(dict(photo=asset(b, u, db, id)))
            status = "샘플 검토"
        elif action in ["retry", "accept"]:
            allow("brand", "샘플 검토")
            require(u["active"], "검수 구독이 중지되었습니다.")
            status = "샘플 수정" if action == "retry" else "샘플 승인"
            j["samples"][-1].update(
                result=status,
                note=string(b, "note") if action in ("retry", "reject") else "",
            )
        elif action == "start":
            allow("studio", "샘플 승인")
            status = "본 촬영"
        elif action == "deliver":
            allow("studio", "본 촬영", "수정 요청")
            check(isinstance(b.get("photos"), dict))
            for i, items in enumerate(j["files"]):
                if not items or items[-1]["result"] == "반려":
                    items.append(
                        dict(
                            photo=asset({"photo": b["photos"].get(str(i))}, u, db, id),
                            result="대기",
                        )
                    )
            status = "납품 검수"
        elif action in ["pass", "reject"]:
            allow("brand", "납품 검수")
            require(u["active"], "검수 구독이 중지되었습니다.")
            i = b.get("index")
            check(type(i) == int and 0 <= i < len(j["files"]))
            item = j["files"][i][-1]
            check(item["result"] == "대기")
            item.update(
                result="승인" if action == "pass" else "반려",
                note=string(b, "note") if action in ("retry", "reject") else "",
            )
            results = [items[-1]["result"] for items in j["files"]]
            if "대기" not in results:
                status = "수정 요청" if "반려" in results else "완료"
        else:
            check(False)
    note = (
        string(b, "note") if action in ["decline", "change", "retry", "reject"] else ""
    )
    if action in ["return", "confirmReturn"]:
        note = j["returnState"]
    if action in ["pass", "reject"]:
        note = j["cuts"][i] + " " + item["result"] + " " + note
    j["status"] = status
    j["events"].append(
        dict(
            time=datetime.now().strftime("%Y.%m.%d %H:%M"),
            by=u["name"],
            status=status,
            note=note,
        )
    )
    db.execute("UPDATE jobs SET doc=? WHERE id=?", (encode(j), id))
    return id
