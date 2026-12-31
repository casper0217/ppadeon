import json
import re
import secrets
from datetime import date, datetime
from hashlib import sha256
from sqlite3 import Connection, Row
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from .core import (
    check,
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
    write_transaction,
)
from .media import asset, delivery_photo_digest
from .media_trace import request_trace

router = APIRouter()

CUT_TYPES = {
    "정면": "front",
    "후면": "back",
    "측면": "side",
    "디테일": "detail",
    "세부": "detail",
    "확대": "closeup",
}

BACKGROUND_RESIDUE_REASONS = {
    "배경 잔여",
    "배경 제거 미흡",
    "배경이 남았어요",
    "배경이 남았습니다",
    "배경이 남아 있어요",
    "배경이 남아 있습니다",
}
FRAMING_MISMATCH_REASONS = {
    "구도 불일치",
    "샘플과 구도가 달라요",
    "승인 샘플과 구도가 다릅니다",
    "승인 샘플과 구도가 달라요",
    "구도가 승인 샘플과 다릅니다",
    "구도가 승인 샘플과 달라요",
}


def cut_label(cut: dict) -> str:
    return f"{cut['product']} · {cut['view']} {cut['sequence']}"


def needs_submission(versions: list[dict]) -> bool:
    return not versions or versions[-1]["result"] == "반려"


def rework_guidance(reason: str) -> dict[str, str]:
    normalized = " ".join(reason.split()).rstrip(".!。！").rstrip()
    normalized = normalized.replace("테스트 촬영본", "샘플")
    if normalized in BACKGROUND_RESIDUE_REASONS:
        return {
            "code": "background_residue",
            "message": "원본을 보존하고 사본에서 배경이 남은 부분의 마스크를 보정한 뒤 가장자리를 다시 확인해 주세요.",
        }
    if normalized in FRAMING_MISMATCH_REASONS:
        return {
            "code": "framing_mismatch",
            "message": "승인 테스트 촬영본과 제품 위치, 여백, 각도를 대조하고 편집으로 맞추기 어려우면 해당 컷을 다시 촬영해 주세요.",
        }
    return {
        "code": "manual_review",
        "message": "작업자가 반려 사유와 승인 테스트 촬영본을 확인한 뒤 재작업 방법을 정해 주세요.",
    }


def work_order_products(doc: dict) -> list[dict]:
    details = doc.get("cutDetails")
    require(
        details and len(details) == len(doc["cuts"]) == len(doc["files"]),
        "제품과 컷이 연결되지 않았습니다. 작업지시를 만들기 전에 컷 매핑을 확인해 주세요.",
        409,
    )
    cut_ids = set()
    products = {}
    for index, (cut, label, versions) in enumerate(
        zip(details, doc["cuts"], doc["files"], strict=True)
    ):
        require(
            cut_label(cut) == label,
            "제품별 컷 순서와 납품 순서가 일치하지 않습니다. 컷 매핑을 확인해 주세요.",
            409,
        )
        cut_id = cut["id"]
        require(cut_id not in cut_ids, "작업지시에 중복된 컷 ID가 있습니다.", 409)
        cut_ids.add(cut_id)
        product = products.setdefault(
            cut["productId"],
            {"id": cut["productId"], "label": cut["product"], "cuts": []},
        )
        cut_type = CUT_TYPES.get(cut["view"], "other")
        required = needs_submission(versions)
        work_cut = {
            "id": cut_id,
            "label": cut["view"],
            "type": cut_type,
            "sequence": cut["sequence"],
            "index": index,
            "processing": "preserve"
            if cut_type in {"detail", "closeup"}
            else "manual_review",
            "needsSubmission": required,
        }
        if versions and required:
            reason = versions[-1].get("note")
            reason = reason if isinstance(reason, str) else ""
            if reason.strip():
                work_cut["rejectionReason"] = reason
            work_cut["reworkGuidance"] = rework_guidance(reason)
        product["cuts"].append(work_cut)
    return list(products.values())


def studio_work_order_doc(job_id: int, u, db) -> dict:
    require(u and u["role"] == "studio")
    job_id = positive_id(job_id)
    row = db.execute(
        "SELECT doc FROM jobs WHERE id=? AND studio=?", (job_id, u["id"])
    ).fetchone()
    require(row, "프로젝트를 찾을 수 없습니다.", 404)
    require(u["active"], "구독이 중지되었습니다.")
    doc = decode(row["doc"])
    samples = doc["samples"]
    require(
        doc["status"] in {"본 촬영", "수정 요청"}
        and samples
        and samples[-1].get("result") == "샘플 승인",
        "테스트 촬영본을 승인하고 본 촬영을 시작한 뒤 작업지시를 조회할 수 있습니다.",
        409,
    )
    return doc


@router.get("/api/jobs/{job_id}/work-order")
def get_work_order(
    job_id: int,
    u: Annotated[Row | None, Depends(me)],
    db: Annotated[Connection, Depends(tx)],
):
    doc = studio_work_order_doc(job_id, u, db)
    products = work_order_products(doc)
    samples = doc["samples"]
    approved_photo = asset(samples[-1], u, db, job_id)
    return {
        "schemaVersion": 1,
        "projectId": job_id,
        "revision": len(doc["events"]),
        "stage": "revision" if doc["status"] == "수정 요청" else "main",
        "approvedSample": {
            "id": approved_photo.rsplit("/", 1)[-1],
            "version": len(samples),
        },
        "criteria": {"notes": doc["criteria"], "preserveOriginal": True},
        "products": products,
    }


@router.get("/api/jobs/{job_id}/delivery-check")
def delivery_check(
    job_id: int,
    u: Annotated[Row | None, Depends(me)],
    db: Annotated[Connection, Depends(tx)],
    revision: Annotated[int, Query(ge=0)],
    cut_ids: Annotated[list[str] | None, Query(alias="cutIds", max_length=30)] = None,
):
    doc = studio_work_order_doc(job_id, u, db)
    require(
        revision == len(doc["events"]),
        "작업지시가 변경되었습니다. 최신 작업지시를 다시 받아 주세요.",
        409,
    )
    products = work_order_products(doc)
    prepared = set(cut_ids or [])
    known = {cut["id"] for product in products for cut in product["cuts"]}
    check(prepared <= known, "작업지시에 없는 컷 ID입니다.")
    missing = [
        {
            "productId": product["id"],
            "productName": product["label"],
            "cutId": cut["id"],
            "cutName": cut["label"],
            "sequence": cut["sequence"],
            "index": cut["index"],
        }
        for product in products
        for cut in product["cuts"]
        if cut["needsSubmission"] and cut["id"] not in prepared
    ]
    return {"revision": revision, "missingCuts": missing}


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
def job(b: dict, req: Request):
    operation = {"deliver": "delivery", "new": "project_create"}.get(
        b.get("action") if isinstance(b.get("action"), str) else None, "project_request",
    )
    trace = request_trace(req, operation)
    trace.stage = "db_connect"
    with write_transaction(req) as db:
        trace.stage = "authorization"
        result = update_job(b, me(req, db), db, trace)
        trace.stage = "db_commit"
    trace.stage = "complete"
    return result


def creation_receipt(b, u, db):
    request_id = b.get("requestId")
    if request_id is None:
        return None, None
    check(
        isinstance(request_id, str) and re.fullmatch(r"[0-9a-f]{32}", request_id),
        "의뢰 요청 ID가 올바르지 않습니다.",
    )
    digest = sha256(json.dumps(b, sort_keys=True).encode()).hexdigest()
    # The brand row serializes matching submissions on PostgreSQL; SQLite already
    # holds a write transaction. The receipt is committed with the new project.
    db.execute(locked("SELECT id FROM users WHERE id=?"), (u["id"],)).fetchone()
    previous = db.execute(
        "SELECT id,doc FROM jobs WHERE brand=? AND doc->>'creationRequestId'=?",
        (u["id"], request_id),
    ).fetchone()
    if previous:
        require(
            decode(previous["doc"]).get("creationDigest") == digest,
            "이미 저장된 의뢰입니다. 목록을 확인하고 다른 의뢰는 새로 작성해 주세요.",
            409,
        )
        return previous["id"], None
    return None, {"creationRequestId": request_id, "creationDigest": digest}


def request_details(b):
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
        cuts = [cut_label(cut) for cut in details]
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
    budget = b.get("budget")
    check(
        type(budget) in (int, str) and re.fullmatch(r"[0-9]{1,9}", str(budget)) and int(budget) > 0,
        "희망 견적은 1원부터 999,999,999원까지 입력해 주세요.",
    )
    return details, cuts, budget


def update_job(b, u, db, trace, *, selected_bid=None):
    require(u)
    action = b.get("action")
    receipt = None
    workflow_note = ""
    if action == "new":
        require(u["role"] == "brand")
        trace.stage = "creation_receipt"
        previous, creation = creation_receipt(b, u, db)
        if previous is not None:
            trace.project_id = previous
            trace.recovery = "idempotent_replay"
            return previous
        studio = db.execute(
            "SELECT * FROM users WHERE id=? AND role='studio' AND active=1",
            (positive_id(b.get("studio")),),
        ).fetchone()
        check(
            studio and dict(studio).get("review_status", "approved") == "approved" and public(studio).get("cover"),
            "현재 의뢰할 수 없는 스튜디오입니다.",
        )
        require(is_qa(u) == is_qa(studio), "테스트 계정은 테스트 계정끼리만 의뢰할 수 있습니다.")
        details, cuts, budget = request_details(b)
        j = dict(
            title=string(b, "title", 80),
            cutDetails=details,
            criteria=string(b, "criteria", 1500),
            cuts=cuts,
            budget=str(int(budget)),
            studio=studio["name"],
            sid=studio["id"],
            returnState="반환 대기" if b.get("returnItem") else "반환 불필요",
            brand=u["name"],
            quotes=[],
            samples=[],
            files=[[] for c in cuts],
            **schedule(b, ["sample", "due"]),
            events=[],
        )
        if selected_bid is not None:
            j["selectedBid"] = selected_bid
            workflow_note = "공개프로젝트에서 작업자를 선정했습니다."
        if creation:
            j.update(creation)
        id = db.execute(
            "INSERT INTO jobs(brand,studio,doc) VALUES(?,?,'{}') RETURNING id",
            (u["id"], studio["id"]),
        ).fetchone()["id"]
        trace.project_id = id
        status = "견적 요청"
    else:
        id = positive_id(b.get("id"))
        trace.project_id = id
        trace.stage = "project_lookup"
        row = db.execute(
            locked("SELECT * FROM jobs WHERE id=? AND (studio=? OR brand=?)"),
            (id, u["id"], u["id"]),
        ).fetchone()
        require(row)
        j = decode(row["doc"])
        status = j["status"]
        version = b.get("version")
        trace.stage = "revision_check"
        trace.revision = version if type(version) is int and version >= 0 else None
        if action in ("deliver", "pass") and type(version) is int and version >= 0:
            target = b.get("photos" if action == "deliver" else "index")
            request = json.dumps([u["id"], action, target], sort_keys=True)
            receipt = sha256(request.encode()).hexdigest()
            # The event at the base version records exactly one successful transition.
            if (
                version < len(j["events"])
                and j["events"][version].get("receipt") == receipt
            ):
                trace.recovery = "idempotent_replay"
                return id
        check(
            type(version) is int and len(j["events"]) == version,
            "다른 작업이 저장되었습니다. 화면을 새로고침해 주세요.",
        )

        def allow(role, *states):
            require(role == u["role"] and status in states)

        if action in ("rateStudio", "removeRating"):
            allow("brand", "완료")
            require(row["brand"] == u["id"] and (u["active"] or action == "removeRating"))
            if action == "rateStudio":
                stars = b.get("stars")
                check(type(stars) is int and 1 <= stars <= 5 and b.get("publish") is True)
                check(not j.get("feedback"), "이 프로젝트는 이미 후기를 등록했습니다.")
                j["feedback"] = dict(stars=stars, body=string(b, "body", 300),
                                     date=date.today().isoformat())
                workflow_note = "촬영 후기 등록"
            else:
                check(j.pop("feedback", None), "등록된 후기가 없습니다.")
                workflow_note = "촬영 후기 삭제"
        elif action in ["return", "confirmReturn"]:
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
                q = schedule(b, ["sample", "due"])
                q.update(
                    {
                        k: number(b, k)
                        for k in ["testCost", "mainCost", "editCost", "otherCost"]
                    }
                )
                if q["otherCost"]:
                    check(isinstance(b.get("otherReason"), str) and b["otherReason"].strip(),
                          "기타 추가비용 사유를 입력해 주세요.")
                    q["otherReason"] = string(b, "otherReason", 300)
                q["terms"] = string(b, "terms", 800)
                # Existing accepted quotes retain their agreed schedule and revision terms.
                j["workflowVersion"] = 2
                j["quotes"].append(q)
                status = "견적 검토"
        elif action in ["change", "approve", "cancel"]:
            allow("brand", "견적 검토", "견적 요청", "재견적 요청")
            if action != "cancel":
                check(status == "견적 검토")
            if action == "approve":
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
            if b.get("carrier") or b.get("tracking"):
                j["shipment"] = dict(carrier=string(b, "carrier", 40), tracking=string(b, "tracking", 40))
                workflow_note = "배송 정보를 등록했습니다."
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
        elif action == "proposeSchedule":
            allow("studio", "샘플 승인")
            require(u["active"] and j.get("workflowVersion") == 2)
            plan = schedule(b, ["shoot", "due"])
            check(plan["shoot"] >= j["quotes"][-1]["sample"], "테스트 촬영일 이후로 일정을 정해 주세요.")
            j["proposedSchedule"] = plan
            workflow_note = f"본 촬영 {plan['shoot']} · 최종 납기 {plan['due']}"
            status = "일정 검토"
        elif action in ("confirmSchedule", "changeSchedule"):
            allow("brand", "일정 검토")
            require(u["active"])
            plan = j.pop("proposedSchedule")
            if action == "confirmSchedule":
                j["confirmedSchedule"] = schedule(plan, ["shoot", "due"])
                status = "일정 확정"
            else:
                workflow_note = string(b, "note")
                status = "샘플 승인"
        elif action == "start":
            allow("studio", "일정 확정" if j.get("workflowVersion") == 2 else "샘플 승인")
            require(u["active"])
            status = "본 촬영"
        elif action == "proposeFee":
            allow("studio", "수정비 협의")
            require(u["active"])
            fee = number(b, "amount")
            reason = string(b, "note", 300)
            j["proposedFee"] = dict(round=j["revisionCount"], amount=fee, reason=reason)
            workflow_note = f"{fee:,}원 · {reason}"
            status = "수정비 검토"
        elif action in ("approveFee", "changeFee"):
            allow("brand", "수정비 검토")
            require(u["active"])
            fee = j.pop("proposedFee")
            if action == "approveFee":
                j.setdefault("approvedFees", []).append(fee)
                workflow_note = f"수정비 {fee['amount']:,}원 승인"
                status = "수정 요청"
            else:
                workflow_note = string(b, "note")
                status = "수정비 협의"
        elif action in ("markPaid", "confirmPaid"):
            allow("brand" if action == "markPaid" else "studio", "완료")
            require(u["active"] and j.get("workflowVersion") == 2)
            record = j["settlement"]
            if action == "markPaid":
                check(record["state"] == "정산 대기")
                record["state"] = "입금 확인 대기"
            else:
                check(record["state"] == "입금 확인 대기")
                record["state"] = "정산 완료"
            workflow_note = f"{record['state']} · {record['amount']:,}원"
        elif action in ("ackZip", "approveZip", "reviseZip"):
            allow("brand", "납품 검수")
            require(u["active"] and row["brand"] == u["id"] and j.get("deliveries"))
            package = j["deliveries"][-1]
            require(package["id"] == b.get("packageId") and package["status"] == "검토 중"
                    and package["studio"] == row["studio"] and package["brand"] == row["brand"])
            if action == "ackZip":
                check(not package.get("received"), "이미 수령을 확인했습니다.")
                package["received"] = datetime.now().strftime("%Y.%m.%d %H:%M")
                workflow_note = f"ZIP v{len(j['deliveries'])} 수령 확인"
            else:
                status = "완료" if action == "approveZip" else "수정 요청"
                package.update(status="승인" if status == "완료" else status,
                               note=string(b, "note") if status == "수정 요청" else "")
        elif action == "deliver":
            trace.stage = "delivery_validation"
            allow("studio", "본 촬영", "수정 요청")
            check(not j.get("deliveries"), "ZIP 납품은 수정본도 ZIP으로 제출하세요.")
            photos = b.get("photos")
            check(isinstance(photos, dict), "컷별로 제출할 사진을 선택해 주세요.")
            valid_indices = {str(i) for i in range(len(j["cuts"]))}
            unknown = next((key for key in photos if key not in valid_indices), None)
            check(
                unknown is None,
                f"목록에 없는 컷 번호입니다 ({str(unknown)[:24]}). 최신 작업지시를 확인해 주세요.",
            )
            required = [i for i, items in enumerate(j["files"]) if needs_submission(items)]
            missing = [
                j["cuts"][i] for i in required if photos.get(str(i)) in (None, "")
            ]
            check(not missing, "필수 컷 사진 누락: " + ", ".join(missing))
            prepared = {}
            seen = {}
            for i, versions in enumerate(j["files"]):
                if not versions or versions[-1]["result"] != "승인":
                    continue
                trace.select_cut(j, i)
                label = j["cuts"][i]
                digest = delivery_photo_digest(
                    versions[-1].get("photo"), u, db, id, label, trace, preserved=True,
                )
                if digest:
                    seen.setdefault(digest, label)
            for i in required:
                trace.select_cut(j, i)
                label = j["cuts"][i]
                path = photos[str(i)]
                check(
                    isinstance(path, str) and path.strip(),
                    f"{label}에 제출할 사진을 확인해 주세요.",
                )
                path = path.strip()
                digest = delivery_photo_digest(path, u, db, id, label, trace)
                trace.stage = "delivery_validation"
                previous = seen.get(digest)
                check(
                    previous is None,
                    f"같은 사진 파일이 중복되었습니다. {previous} / {label}에 서로 다른 사진을 선택해 주세요.",
                )
                seen[digest] = label
                prepared[i] = path
                trace.photo_links.append(
                    {"cut_index": i, "cut_id": trace.cut_id, "photo_id": trace.photo_id}
                )
            trace.clear_cut()
            for i, path in prepared.items():
                j["files"][i].append(dict(photo=path, result="대기"))
            status = "납품 검수"
        elif action in ["pass", "reject"]:
            allow("brand", "납품 검수")
            check(not j.get("deliveries"), "ZIP 전체를 검수해 주세요.")
            require(u["active"], "검수 구독이 중지되었습니다.")
            i = b.get("index")
            check(type(i) == int and 0 <= i < len(j["files"]))
            item = j["files"][i][-1]
            check(item["result"] == "대기")
            item.update(
                result="승인" if action == "pass" else "반려",
                note=string(b, "note") if action in ("retry", "reject") else "",
            )
            if action == "reject" and b.get("point") is not None:
                point = b["point"]
                check(isinstance(point, list) and len(point) == 2
                      and all(type(v) is int and 0 <= v <= 100 for v in point),
                      "사진 안의 위치를 표시해 주세요.")
                item["point"] = point
            results = [items[-1]["result"] for items in j["files"]]
            if "대기" not in results:
                status = "수정 요청" if "반려" in results else "완료"
        else:
            check(False)
    if action != "new" and j.get("workflowVersion") == 2:
        # Count a full round of feedback once, independent of the number of rejected cuts.
        if action in ("reject", "pass", "reviseZip") and status == "수정 요청":
            j["revisionCount"] = j.get("revisionCount", 0) + 1
            if j["revisionCount"] > 1:
                status = "수정비 협의"
        if action in ("pass", "approveZip") and status == "완료":
            quote = j["quotes"][-1]
            amount = sum(quote[k] for k in ("testCost", "mainCost", "editCost", "otherCost"))
            amount += sum(fee["amount"] for fee in j.get("approvedFees", []))
            j["settlement"] = dict(state="정산 대기", amount=amount)
    note = workflow_note
    if action in ("decline", "change", "retry", "reject"):
        note = string(b, "note")
    if action in ["return", "confirmReturn"]:
        note = j["returnState"]
    if action in ("approveZip", "reviseZip"):
        note = f"ZIP v{len(j['deliveries'])} {package['status']} {package['note']}".strip()
    if action in ["pass", "reject"]:
        note = j["cuts"][i] + " " + item["result"] + " " + note
    j["status"] = status
    event = dict(
        time=datetime.now().strftime("%Y.%m.%d %H:%M"),
        by=u["name"],
        status=status,
        note=note,
    )
    if receipt:
        event["receipt"] = receipt
    j["events"].append(event)
    trace.stage = "db_update"
    db.execute("UPDATE jobs SET doc=? WHERE id=?", (encode(j), id))
    return id
