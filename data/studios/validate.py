"""가상 스튜디오 데이터 검사. 저장소 루트에서 실행: python data/studios/validate.py"""

import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
# 웹(web/src, web/backend/core.py)에서 쓰는 값과 같게 유지한다.
CATEGORIES = {
    f"{group} {gender}"
    for group in ("의류", "잡화(ACC)", "이너웨어", "아웃도어")
    for gender in ("MEN", "WOMEN")
} | {"키즈"}
SPECIALTIES = {"의류 누끼컷", "잡화 누끼컷", "고스트컷", "마네킨컷"}
UNITS = {"컷", "건", "시간"}
FIELDS = set(
    "id isFictional demoId name region categories services bio updatedAt".split()
)
# 가상 데이터에는 실제 업체로 이어지는 정보를 넣지 않는다.
CONTACT = re.compile(
    r"https?://|www\.|0\d{1,2}[-. ]?\d{3,4}[-. ]?\d{4}|[\w.+-]+@[\w-]+\.\w+|\d{3}-\d{2}-\d{5}"
)


def check(data):
    sys.path.insert(0, str(HERE.parents[1] / "web"))
    from backend import demo_catalog

    catalog = vars(demo_catalog)
    demo_names = {uid: name for uid, name, *_ in catalog["STUDIOS"]}
    errors, ids, demo_ids, names = [], Counter(), Counter(), {}
    for s in data["studios"]:
        sid = s.get("id", "?")

        def need(ok, message, sid=sid):
            if not ok:
                errors.append(f"{sid}: {message}")

        need(set(s) == FIELDS, f"필드 불일치 {sorted(set(s) ^ FIELDS)}")
        if set(s) != FIELDS:
            continue
        ids[sid] += 1
        need(type(s["demoId"]) is int and demo_names.get(s["demoId"]) == s["name"],
             "웹 시연 계정 번호와 활동명이 일치하지 않음")
        demo_ids[s["demoId"]] += 1
        need(s["isFictional"] is True, "가상 표시 누락")
        need(re.fullmatch(r"ppd-st-\d{4}", sid), "ID 형식")
        need(0 < len(s["name"].strip()) <= 40, "활동명 길이")
        need(0 < len(s["bio"]) <= 300, "소개글 길이")
        cats = s["categories"]
        need(1 <= len(cats) <= 3 and len(set(cats)) == len(cats), "분류 1~3종")
        need(set(cats) <= CATEGORIES, "분류 값")
        kinds = [r["specialty"] for r in s["services"]]
        need(kinds and len(set(kinds)) == len(kinds), "전문 분야 누락 또는 중복")
        for r in s["services"]:
            need(r["specialty"] in SPECIALTIES, "전문 분야 값")
            need(r["unit"] in UNITS, "가격 단위")
            need(type(r["price"]) is int and 0 < r["price"] <= 999_999_999, "가격 금액")
        need(date.fromisoformat(s["updatedAt"]) <= date.today(), "수정일")
        need(not CONTACT.search(json.dumps(s, ensure_ascii=False)), "연락처 또는 주소")
        key = re.sub(r"\s|스튜디오|studio", "", s["name"], flags=re.I).lower()
        names.setdefault(key, []).append(sid)
    errors += [f"{k}: ID 중복" for k, n in [*ids.items(), *demo_ids.items()] if n > 1]
    return errors, [v for v in names.values() if len(v) > 1]


if __name__ == "__main__":
    data = json.loads((HERE / "studios.json").read_text(encoding="utf-8"))
    errors, duplicates = check(data)
    counts = Counter(c for s in data["studios"] for c in s.get("categories", []))
    print(f"가상 스튜디오 {len(data['studios'])}곳")
    print("분류별:", ", ".join(f"{c} {n}" for c, n in counts.items()))
    print("중복 의심:", duplicates or "없음")
    print("\n".join(errors) or "형식 오류 없음")
    sys.exit(bool(errors))
