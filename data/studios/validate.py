"""스튜디오 데이터 검사. 저장소 루트에서 실행: python data/studios/validate.py"""

import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
# 웹(web/src, web/backend/core.py)에서 쓰는 값과 같게 유지한다.
CATEGORIES = set(
    "상의 아우터 팬츠 스커트 원피스 투피스/세트 트레이닝 이너웨어/잠옷 신발 가방".split()
)
SPECIALTIES = set(
    "의류누끼컷 고스트컷 마네킨컷 모델컷 VMD연출컷 영상촬영·기획 웨딩촬영 스냅촬영".split()
)
UNITS = {"컷", "세트", "제품", "SKU", "건", "시간"}
FIELDS = set(
    "id name operator region website itemsStated categories servicesStated specialties "
    "prices sources lastCheckedAt listingConsent status needsReview".split()
)
PRICE_FIELDS = set(
    "service specialty amount unit startingPrice vat conditions sourceUrl".split()
)
PRIVATE = re.compile(
    r"01[016-9][-. ]?\d{3,4}[-. ]?\d{4}|[\w.+-]+@[\w-]+\.\w+|\d{3}-\d{2}-\d{5}"
)
IMAGE = re.compile(r"\.(jpe?g|png|webp|gif)\b", re.I)


def host(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


def day(value, today):
    return (
        re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) and date.fromisoformat(value) <= today
    )


def check(data, today=None):
    today = today or date.today()
    errors, names, hosts, ids = [], {}, {}, Counter()
    for s in data["studios"]:
        sid = s.get("id", "?")
        ids[sid] += 1

        def need(ok, message, sid=sid):
            if not ok:
                errors.append(f"{sid}: {message}")

        need(set(s) == FIELDS, f"필드 불일치 {sorted(set(s) ^ FIELDS)}")
        if set(s) != FIELDS:
            continue
        need(re.fullmatch(r"ppd-st-\d{4}", sid), "ID 형식")
        need(set(s["categories"]) <= CATEGORIES, "의류 종류 값")
        need(set(s["specialties"]) <= SPECIALTIES, "전문 분야 값")
        need(s["website"].startswith("https://"), "홈페이지 주소")
        need(s["sources"], "출처 없음")
        need(all(day(x["checkedAt"], today) for x in s["sources"]), "출처 확인일")
        need(day(s["lastCheckedAt"], today), "최종 확인일")
        need(s["listingConsent"] in {"미확인", "동의", "거절"}, "입점 동의 상태")
        need(
            s["status"] == ("확인 필요" if s["needsReview"] else "확인됨"),
            "상태와 확인 필요 항목 불일치",
        )
        sources = {x["url"] for x in s["sources"]}
        for p in s["prices"]:
            need(set(p) == PRICE_FIELDS, "가격 필드")
            need(type(p["amount"]) is int and p["amount"] > 0, "가격 금액")
            need(p["unit"] in UNITS, "가격 단위")
            need(p["vat"] in {"별도", "포함", "미표기"}, "부가세 표기")
            need(p["specialty"] in SPECIALTIES | {None}, "가격 전문 분야")
            need(p["sourceUrl"] in sources, "가격 출처")
        text = json.dumps(s, ensure_ascii=False)
        need(not PRIVATE.search(text), "전화번호, 이메일 또는 사업자번호 포함")
        need(not IMAGE.search(text), "이미지 주소 포함")
        names.setdefault(
            re.sub(r"\s|스튜디오|studio", "", s["name"], flags=re.I).lower(), []
        ).append(sid)
        hosts.setdefault(host(s["website"]), []).append(sid)
    errors += [f"{sid}: ID 중복" for sid, n in ids.items() if n > 1]
    duplicates = [v for v in [*names.values(), *hosts.values()] if len(v) > 1]
    return errors, duplicates


if __name__ == "__main__":
    data = json.loads((HERE / "studios.json").read_text(encoding="utf-8"))
    errors, duplicates = check(data)
    rows = data["studios"]
    print(f"전체 {len(rows)}곳, 가격 {sum(len(s['prices']) for s in rows)}건")
    print(f"가격 있음 {sum(bool(s['prices']) for s in rows)}곳")
    print(f"확인 필요 {sum(s['status'] == '확인 필요' for s in rows)}곳")
    print("중복 의심:", duplicates or "없음")
    print("\n".join(errors) or "형식 오류 없음")
    sys.exit(bool(errors))
