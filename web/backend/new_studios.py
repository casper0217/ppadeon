"""메인페이지 '신규 입점 스튜디오'에 보일 곳과 사진을 정한다.

new-studios.json 한 곳에서만 관리한다. 회원의 가입일이나 저장된 프로필은 바꾸지 않는다.
  studio          스튜디오 폴더 코드(예: W06) 또는 회원 번호
  isNewStudio     false로 바꾸면 목록에서 빠진다
  newStudioOrder  보이는 순서
  images          통합 사진 목록의 image_id 두 개. 비우면 서로 다른 컷으로 고른다
"""

import json
from pathlib import Path

from . import cuts

ROWS = json.loads(Path(__file__).with_name("new-studios.json").read_text(encoding="utf-8"))
# 상품 전체 모습을 보여 주기 어려워 자동으로 고를 때 첫 사진에 쓰지 않는 컷
PARTIAL = ("디테일컷", "기획전컷")


def _photos(profile, shown, wanted):
    """그 스튜디오가 공개한 확인된 사진 두 장. 다른 곳 사진으로 채우지 않는다."""
    works = dict(zip([shown["cover"], *shown["gallery"]], shown["workShots"]))
    if wanted:
        urls = {i: url for url, i in cuts.image_ids(cuts.with_catalog_photos(profile)).items()}
        picked = [urls[i] for i in wanted if urls.get(i) in works
                  and cuts.IMAGES[i]["validation_passed"]]
    else:
        first = next((u for u, cut in works.items() if cut not in PARTIAL), None)
        second = next((u for u, cut in works.items()
                       if first and cut not in ("기획전컷", works[first])), None)
        picked = [first, second]
    picked = [url for url in dict.fromkeys(picked) if url]
    return picked if len(picked) == 2 else []


def mark(pairs, rows=None):
    """(저장된 프로필, 공개용 프로필) 목록에서 조건을 갖춘 곳에만 신규 입점 표시를 붙인다."""
    left = {}
    for profile, shown in pairs:
        for key in ("isNewStudio", "newStudioOrder", "newStudioPhotos"):
            shown.pop(key, None)
        code = profile.get("portfolioCode") or profile.get("imageCode")
        for name in (code, profile["id"]):
            # 같은 폴더 코드를 쓰는 테스트 계정보다 실제 회원을 먼저 쓴다.
            if name and (name not in left or left[name][0].get("isQA")):
                left[name] = profile, shown
    for row in ROWS if rows is None else rows:
        profile, shown = left.get(row["studio"], (None, None))
        if not row["isNewStudio"] or not shown or "isNewStudio" in shown:
            continue
        photos = _photos(profile, shown, row.get("images"))
        if photos and shown.get("services") and shown.get("bio"):
            shown.update(isNewStudio=True, newStudioOrder=row["newStudioOrder"],
                         newStudioPhotos=photos)
