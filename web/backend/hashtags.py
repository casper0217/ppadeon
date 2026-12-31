"""스튜디오가 상품에 적은 해시태그로 질문에 맞는 곳을 찾는다.

비슷한 말은 tag-groups.json에서 한 묶음으로 본다. 화면의 src/components/hashtags.ts도
같은 파일과 규칙을 쓴다. 묶음에 없는 태그는 적힌 말 그대로 한 묶음이 된다.
"""

import json
import re
import unicodedata
from pathlib import Path

GROUPS = json.loads(Path(__file__).with_name("tag-groups.json").read_text(encoding="utf-8"))


def _plain(text):
    return re.sub(r"[#\s·]", "", unicodedata.normalize("NFC", str(text or "")).lower())


def tags_of(studio):
    """상품마다 적은 해시태그를 겹치지 않게 모은다. '심플/모던'은 둘로 나눈다."""
    services = studio.get("services")
    found = {}
    for service in services if isinstance(services, list) else []:
        tags = service.get("tags") if isinstance(service, dict) else None
        for tag in tags if isinstance(tags, list) else []:
            for part in str(tag).split("/"):
                if _plain(part):
                    found.setdefault(_plain(part), part.strip().lstrip("#"))
    return list(found.values())


def group_of(tag):
    text = _plain(tag)
    return next((g["name"] for g in GROUPS if any(w in text for w in g["words"])), text)


def wanted(message, studios):
    """질문에 담긴 해시태그 묶음. 묶음의 말이나 스튜디오가 적은 태그가 그대로 있으면 찾는다."""
    text = _plain(message)
    groups = {g["name"] for g in GROUPS if any(w in text for w in g["words"])}
    return groups | {group_of(tag) for studio in studios for tag in studio.get("tags", [])
                     if len(_plain(tag)) > 1 and _plain(tag) in text}


def matching(studio, groups):
    """찾는 묶음에 드는, 스튜디오가 실제로 적은 해시태그"""
    return [tag for tag in studio.get("tags", []) if group_of(tag) in groups]
