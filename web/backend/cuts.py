"""사진의 컷 종류를 정하고 컷 상품과 잇는 공통 규칙.

스튜디오 목록, 상품, 견적, 추천, 관리자 화면이 모두 여기서 만든 결과를 쓴다.
맞는 사진이 없을 때 다른 사진으로 대신하지 않는다.
"""

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).parent
TYPES = json.loads((HERE / "cut-types.json").read_text(encoding="utf-8"))
NAMES = tuple(t["name"] for t in TYPES)
TYPE_OF = {t["name"]: t["type"] for t in TYPES}
_WORDS = {
    word.replace(" ", ""): t["name"] for t in TYPES for word in (t["name"], *t["words"])
}
# 가방·신발만 놓고 찍은 사진. 옷에 쓰면 바닥컷, 고스트컷과 헷갈리므로 잡화에만 붙인다.
ACCESSORY_ONLY = "제품 단독컷"
DIRECTIONS = {
    "정면": "front",
    "후면": "back",
    "측면": "side",
    "사선": "three_quarter",
    "정면워킹": "front_walking",
    "측면워킹": "side_walking",
    "사선워킹": "three_quarter_walking",
    "탑뷰": "top",
    "가로형": "landscape",
}
# 실제 촬영 방식이 아니라 배경 처리를 뜻해 더는 쓰지 않는 상품 이름
RETIRED = ("의류 누끼컷", "잡화 누끼컷")

OPEN = "공개"
NO_PHOTO = "이미지 등록 필요"
UNSURE = "컷 종류 확인 필요"


def canonical(name):
    """'마네킨컷', '바닥컷(탑 촬영)'처럼 다르게 적은 이름을 정해진 이름으로 맞춘다."""
    text = re.sub(r"\(.*?\)|\s", "", unicodedata.normalize("NFC", str(name or "")))
    return _WORDS.get(text, "")


def fits(cut, category):
    """그 분류의 사진에 붙일 수 있는 컷 종류인지 확인한다."""
    return cut != ACCESSORY_ONLY or category.startswith(("잡화", "ACCESSORIES"))


def in_text(text):
    """검색어나 질문에 적힌 컷 종류를 찾는다."""
    text = re.sub(r"\s+", "", unicodedata.normalize("NFC", text))
    return next((name for word, name in _WORDS.items() if word in text), "")


def parse_filename(name):
    """[스튜디오ID]_[상품명]_[컷종류]_[촬영방향]_[번호].png 형식의 파일 이름을 나눈다.

    형식이 달라도 컷 종류가 한 가지만 적혀 있으면 cut에 담는다. main, alternate,
    대표컷 같은 말은 촬영 방식으로 보지 않는다.
    """
    text = unicodedata.normalize("NFC", unquote(str(name or "")))
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", re.split(r"[\\/]", text)[-1]).strip()
    words = [re.sub(r"\d+$", "", w) or w for w in re.split(r"[_\s()\-]+", stem) if w]
    found = {_WORDS[w] for w in words if w in _WORDS}
    result = {"cut": found.pop() if len(found) == 1 else ""}
    parts = [p.strip() for p in stem.split("_")]
    if len(parts) == 5 and canonical(parts[2]):
        number = parts[4].split("(")[0].strip()
        if number.isdigit():
            result = {
                "cut": canonical(parts[2]),
                "studio_id": parts[0].upper(),
                "product_name": parts[1],
                "direction": DIRECTIONS.get(parts[3].replace(" ", ""), parts[3]),
                "number": number,
            }
    return result


# data/studios/labels/build.py가 파일명·메타데이터·육안 판정을 대조해 만든 327장의 목록
IMAGES, _BY_URL, _BY_ROLE = {}, {}, {}


def use_images(rows):
    IMAGES.clear(), _BY_URL.clear(), _BY_ROLE.clear()
    for row in rows:
        IMAGES[row["image_id"]] = _BY_URL[row["image_url"]] = row
        if row["original_role"]:
            _BY_ROLE[row["studio_id"], row["original_role"]] = row


use_images(json.loads((HERE / "images.json").read_text(encoding="utf-8")))


def _pack(profile):
    code = profile.get("portfolioCode") or profile.get("imageCode")
    # 팀 테스트 계정은 원래 사진 묶음과 별도로 T01~T05 코드를 쓴다.
    if profile.get("isQA") and profile.get("photoSource") != "local":
        return {"T01": "W01", "T02": "A01", "T03": "P01",
                "T04": "O01", "T05": "K01"}.get(code, code)
    return code


def with_catalog_photos(profile):
    """기존 QA 기본 사진 5장이 그대로인 경우에만 같은 묶음의 추가 컷을 연결한다."""
    if not profile.get("isQA") or not profile.get("cover") or len(profile.get("gallery") or []) != 4:
        return profile
    # 팀 계정의 기존 사진은 분류만 한다. 추가 컷은 원래 스튜디오에만 한 번 연결한다.
    code = profile.get("portfolioCode")
    rows = [r for r in IMAGES.values() if r["studio_id"] == code]
    originals = [r for r in rows if r["original_role"]]
    if len(originals) != 5:
        return profile
    ids = [r["image_id"] for r in originals]
    notes = [r["product_name"] + " · " + r["original_role"] for r in originals]
    # 예전 자료는 설명, 새로 가져온 자료는 사진 번호만 있다. 편집 후 삭제한 컷은 복구하지 않는다.
    if profile.get("workNotes") != notes and (
        "workShots" in profile or profile.get("workImages") != ids
    ):
        return profile
    extra = [r for r in rows if not r["original_role"] and r["is_available"]]
    if not extra:
        return profile
    return dict(profile,
                gallery=[*profile["gallery"], *(r["image_url"] for r in extra)],
                workImages=[*ids, *(r["image_id"] for r in extra)])


def _record(profile, i, path):
    """통합 목록에 있는 사진인지 찾는다. 스튜디오 코드가 다르면 연결하지 않는다."""
    ids, notes = profile.get("workImages") or [], profile.get("workNotes") or []
    code = _pack(profile)
    row = IMAGES.get(ids[i]) if i < len(ids) and ids[i] else _BY_URL.get(path)
    if not row and code and i < len(notes):
        # 예전 QA 자료에는 사진 번호 대신 '상품 · 대표컷' 같은 설명만 있다.
        row = _BY_ROLE.get((code, str(notes[i]).split(" · ")[-1]))
    same = not code or not row or row["studio_id"] == code
    return row, bool(row and same and row["is_available"])


def image_ids(profile):
    """사진 경로마다 통합 목록의 번호를 찾는다. 프로필을 다시 저장할 때 번호를 이어 쓴다."""
    paths = [profile.get("cover"), *(profile.get("gallery") or [])]
    rows = ((path, _record(profile, i, path)[0]) for i, path in enumerate(paths))
    return {path: row["image_id"] for path, row in rows if row}


def _photos(profile, public):
    kinds = profile.get("workCategories") or []
    shots = profile.get("workShots") or []
    notes = profile.get("workNotes") or []
    base = (profile.get("categories") or [profile.get("category") or ""])[0]
    seen_paths, seen_hashes = set(), set()
    for i, path in enumerate([profile["cover"], *(profile.get("gallery") or [])]):
        row, usable = _record(profile, i, path)
        photo = dict(path=path, kind=kinds[i] if i < len(kinds) else base, role="", tags=[])
        if row:
            photo.update(note=row["product_name"], cut="")
            if usable:
                photo.update(cut=row["primary_label"], tags=row["secondary_labels"],
                             role=row["original_role"])
        else:
            # 직접 올린 사진은 스튜디오가 고른 컷 종류를 쓴다. 저장할 때 파일 이름과 대조한다.
            photo.update(note=notes[i] if i < len(notes) else "",
                         cut=canonical(shots[i]) if i < len(shots) else "")
        if not fits(photo["cut"], photo["kind"]):
            photo["cut"] = ""
        if public and photo["cut"]:
            if path in seen_paths or (row and row["sha256"] in seen_hashes):
                continue
            seen_paths.add(path)
            if row:
                seen_hashes.add(row["sha256"])
        yield photo


def _services(profile, photos):
    held = {p["cut"] for p in photos}
    roles = {p["role"]: p["cut"] for p in photos if p["cut"] and p["role"]}
    seen = set()
    for item in profile["services"]:
        old = item["specialty"]
        # 누끼컷 상품은 상품 전체를 찍은 대표 사진의 실제 촬영 방식으로 다시 분류한다.
        name = (
            roles.get("대표컷") or roles.get("다른 각도") or ""
            if old in RETIRED
            else canonical(old)
        )
        if not name or name in seen:
            yield {**item, "status": UNSURE}
            continue
        seen.add(name)
        renamed = {} if name == old else {"formerly": old}
        yield {**item, "specialty": name, **renamed,
               "status": OPEN if name in held else NO_PHOTO}


def resolve(profile, public=True):
    """저장된 프로필에서 사진의 컷 종류와 상품의 공개 여부를 계산한다.

    public이면 확인된 사진과 그 사진이 있는 상품만 남긴다. 아니면 모두 돌려주고
    상품에 status를 붙인다. 저장된 상품과 가격은 바꾸지 않는다.
    """
    if not profile.get("cover"):
        return profile
    profile = with_catalog_photos(profile)
    photos = list(_photos(profile, public))
    result = dict(profile)
    if "services" in profile:
        result["services"] = list(_services(profile, photos))
    if public:
        cover = photos[0]
        photos = [p for p in photos if p["cut"]]
        if photos and photos[0] is not cover:
            # 대표 사진이 확인 전이면 상품 전체가 보이는 사진을 앞에 둔다.
            photos.sort(key=lambda p: p["cut"] in ("디테일컷", "기획전컷"))
        for key in ("workImages", "workFiles", "imageCode"):
            result.pop(key, None)
        if "services" in profile:
            result["services"] = [
                {k: v for k, v in s.items() if k not in ("status", "formerly")}
                for s in result["services"]
                if s["status"] == OPEN
            ]
            result["price"] = min((s["price"] for s in result["services"]), default=None)
    result.update(
        cover=photos[0]["path"] if photos else None,
        gallery=[p["path"] for p in photos[1:]],
        workCategories=[p["kind"] for p in photos],
        workShots=[p["cut"] for p in photos],
        workTags=[p["tags"] for p in photos],
        workNotes=[p["note"] for p in photos],
    )
    return result
