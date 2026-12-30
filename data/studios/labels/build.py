"""파일명, 메타데이터, 육안 판정을 대조해 사진 327장의 통합 목록을 만든다.

사용법: web 폴더의 가상환경으로 python data/studios/labels/build.py
source/         받은 라벨 자료 그대로 (고치지 않는다)
labels.txt      기존 사진 230장을 직접 보고 적은 판정
visual_new.csv  신규 사진 97장을 직접 보고 적은 판정
decisions.csv   받은 자료에서 미분류였다가 나중에 정한 컷 종류
"""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[2] / "web"
SITE = WEB / "backend/images.json"
sys.path.insert(0, str(WEB))
from backend import cuts, demo_catalog  # noqa: E402

FILES = ("main", "alternate", "detail", "styled", "campaign")
CODES = dict(
    M="마네킹컷", G="고스트컷", F="바닥컷", H="옷걸이컷",
    P="모델컷", D="디테일컷", S="연출컷", C="기획전컷", U="제품 단독컷",
)  # fmt: skip


def load(name):
    return json.loads((HERE / "source" / name).read_text(encoding="utf-8-sig"))


def rows_of(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def seen_by_eye():
    looked = {}
    for line in (HERE / "labels.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            key, first, _, _, evidence, *_ = line.split("|")
            looked[f"{key[:3]}_{int(key[4:])}"] = CODES.get(first, ""), evidence
    for r in rows_of(HERE / "visual_new.csv"):
        looked[r["image_id"]] = r["cut"], r["evidence"]
    return looked


def verdict(name_cut, meta_cut, eye_cut, passed, exists):
    """공개 여부와 이유. 하나라도 어긋나면 공개하지 않는다."""
    if not exists:
        return False, "파일 없음"
    if name_cut and name_cut != meta_cut:
        return False, "파일명과 메타데이터 불일치"
    if eye_cut != meta_cut:
        return False, "실제 이미지와 불일치"
    if not meta_cut:
        return False, "미분류"
    if not passed:
        return False, "검수 미통과"
    return True, "세 가지 일치" if name_cut else "메타데이터와 실제 이미지 일치"


def build():
    looked, rows = seen_by_eye(), []
    decided = {r["image_id"]: r["cut"] for r in rows_of(HERE / "decisions.csv")}
    for r in [*load("existing/image_labels.json"), *load("image_labels.json")]:
        key = r["image_id"]
        parsed = {"cut": ""}
        if r["dataset"] == "new":
            parsed = cuts.parse_filename(r["file_name"])
            assert parsed["studio_id"] == r["studio_id"], key
            assert parsed["product_name"] == r["product_name"].replace(" ", ""), key
            assert parsed["direction"] == r["direction"], key
            file = key
        else:
            # 기존 파일명의 detail, styled 같은 말은 역할이라 컷 종류로 읽지 않는다.
            n = int(key[-1])
            file = f"{r['studio_id']}_{n:02}_{FILES[n - 1]}"
        url = f"/photos/samples/{file}.webp"
        if key in decided:
            assert not r["primary_label"], key
            r = {**r, "primary_label": decided[key], "validation_passed": True}
        meta = cuts.canonical(r["primary_label"])
        assert cuts.fits(meta, r["category"]), key
        eye, evidence = looked[key]
        exists = (WEB / "public" / url[1:]).is_file()
        ok, status = verdict(parsed["cut"], meta, eye, r["validation_passed"], exists)
        kept = "direction original_role source_image_id pair_id mannequin_visible model_visible hanger_visible three_dimensional_volume interior_visible sha256 validation_passed"
        rows.append(
            dict(
                image_id=key,
                studio_id=r["studio_id"],
                category=r["category"],
                product_name=r["product_name"],
                file_name=r["file_name"],
                image_url=url,
                filename_cut_type=cuts.TYPE_OF.get(parsed["cut"]),
                metadata_cut_type=cuts.TYPE_OF.get(meta),
                visual_cut_type=cuts.TYPE_OF.get(eye),
                cut_type=cuts.TYPE_OF[meta] if ok else None,
                primary_label=meta if ok else None,
                secondary_labels=[cuts.canonical(c) for c in r["secondary_labels"]],
                **{k: r[k] for k in kept.split()},
                is_available=ok,
                status=status,
                evidence=evidence,
            )
        )
    return rows


def check(rows):
    by_id = {r["image_id"]: r for r in rows}
    assert len(by_id) == len(rows) and len({r["studio_id"] for r in rows}) == 46
    # 같은 파일이 두 번 들어오지 않았는지 원본과 웹용 사진을 모두 확인한다.
    assert len({r["sha256"] for r in rows}) == len(rows), "원본 중복"
    web = [WEB / "public" / r["image_url"][1:] for r in rows]
    hashes = {hashlib.sha256(p.read_bytes()).digest() for p in web if p.is_file()}
    assert len(hashes) == sum(p.is_file() for p in web), "웹용 사진 중복"
    for p in rows_of(HERE / "source/pairs.csv"):
        m, g = by_id[p["mannequin_id"]], by_id[p["ghost_id"]]
        assert (m["cut_type"], g["cut_type"]) == ("mannequin", "ghost"), p
        assert (m["studio_id"], m["product_name"]) == (g["studio_id"], g["product_name"])
        assert g["source_image_id"] == m["image_id"] and p["source_sha256"] == m["sha256"]


def table(name, rows):
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, rows[0])
        out.writeheader()
        out.writerows(rows)


def reports(rows):
    counts, held = Counter(), defaultdict(Counter)
    for r in rows:
        counts[r["primary_label"] or "미분류"] += 1
        held[r["studio_id"]][r["primary_label"] or "미분류"] += 1
    studios, hidden, products = [], [], Counter()
    for _, name, profile in demo_catalog.profiles():
        code = profile["imageCode"]
        view = cuts.resolve(profile, public=False)
        shown = [s["specialty"] for s in view["services"] if s["status"] == cuts.OPEN]
        for s in view["services"]:
            products[s["status"]] += 1
            if s["status"] != cuts.OPEN:
                hidden.append(
                    dict(studio_id=code, studio=name, product=s["specialty"],
                         price=s["price"], status=s["status"])
                )  # fmt: skip
        studios.append(
            {
                "studio_id": code,
                "studio": name,
                "category": view["category"],
                "보유 컷 종류 수": sum(held[code][c] > 0 for c in cuts.NAMES),
                **{c: held[code][c] for c in (*cuts.NAMES, "미분류")},
                "공개 상품": " / ".join(shown),
                "숨긴 상품": " / ".join(
                    f"{s['specialty']} ({s['status']})"
                    for s in view["services"]
                    if s["status"] != cuts.OPEN
                ),
                "사진이 없는 컷 종류": " / ".join(c for c in cuts.NAMES if not held[code][c]),
            }
        )
    table("studio_cut_types.csv", sorted(studios, key=lambda r: r["studio_id"]))
    table("hidden_products.csv", sorted(hidden, key=lambda r: r["studio_id"]))
    shown = "image_id studio_id product_name file_name status evidence".split()
    table("held_images.csv", [{k: r[k] for k in shown} for r in rows if not r["is_available"]])
    summary = dict(
        images=len(rows),
        available=sum(r["is_available"] for r in rows),
        missing_files=sum(r["status"] == "파일 없음" for r in rows),
        status=dict(Counter(r["status"] for r in rows)),
        cut_types={c: counts[c] for c in (*cuts.NAMES, "미분류")},
        products=dict(products),
    )
    text = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    (HERE / "summary.json").write_text(text, encoding="utf-8")
    print(text)


def main():
    rows = build()
    check(rows)
    SITE.write_text(
        json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    cuts.use_images(rows)
    reports(rows)


if __name__ == "__main__":
    main()
