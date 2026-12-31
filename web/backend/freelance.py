"""Public fields for a photographer's professional profile."""

import json
from datetime import date
from pathlib import Path

from .core import check, string

OPTIONS = json.loads(Path(__file__).with_suffix(".json").read_text("utf-8"))


def professional_info(data):
    check(isinstance(data, dict), "프리랜서 정보를 입력해 주세요.")
    group = string(data, "group", 30)
    duty = string(data, "duty", 30)
    check(duty in OPTIONS["jobs"].get(group, []), "직군에 맞는 직무를 선택하세요.")
    info = {"group": group, "duty": duty}
    for key, choices in (
        ("workplace", OPTIONS["workplaces"]),
        ("schedule", OPTIONS["schedules"]),
        ("experience", OPTIONS["experience"]),
        ("team", ("개인", "팀")),
    ):
        check(data.get(key) in choices, "활동 조건을 확인해 주세요.")
        info[key] = data[key]
    if data.get("affiliation") or info["team"] == "팀":
        info["affiliation"] = string(data, "affiliation", 40)
    try:
        available = date.fromisoformat(string(data, "available", 10))
    except ValueError:
        check(False, "시작 가능일을 확인해 주세요.")
    info["available"] = available.isoformat()
    return info
