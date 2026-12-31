"""Read allowlisted QA settings without expanding values from the local environment."""

import re
from pathlib import Path

FIELDS = {
    f"PPA_{provider}_CLIENT_{field}"
    for provider in ("GOOGLE", "KAKAO", "NAVER")
    for field in ("ID", "SECRET")
} | {"PPA_SMTP_HOST", "PPA_SMTP_PORT", "PPA_SMTP_FROM", "PPA_SMTP_USER", "PPA_SMTP_PASSWORD"
} | {"SERPAPI_API_KEY", "PPA_QA_OPENAI_API_KEY", "PPA_QA_OPENAI_MODEL"}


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
    api_key = settings.pop("PPA_QA_OPENAI_API_KEY", "")
    model = settings.pop("PPA_QA_OPENAI_MODEL", "")
    if api_key:
        settings.update(OPENAI_API_KEY=api_key, PPA_CHATBOT_PROVIDER="openai")
        if model:
            settings["PPA_OPENAI_MODEL"] = model
    return settings
