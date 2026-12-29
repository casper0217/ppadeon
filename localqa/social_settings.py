"""Read allowlisted QA settings without expanding values from the local environment."""

import re
from pathlib import Path

FIELDS = {
    f"PPA_{provider}_CLIENT_{field}"
    for provider in ("GOOGLE", "KAKAO", "NAVER")
    for field in ("ID", "SECRET")
} | {"SERPAPI_API_KEY"}


def qa_settings(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    settings = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        name = name.strip()
        if not sep or name not in FIELDS:
            continue
        match = re.fullmatch(r"""\s*(?:"([^"]*)"|'([^']*)'|([^\s'"#]*))\s*(?:#.*)?""", value)
        if match:
            settings[name] = next(part for part in match.groups() if part is not None)
    return settings
