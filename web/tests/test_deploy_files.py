"""서버가 읽는 JSON이 배포 목록에서 빠지면 서버가 시작하지 못한다."""

from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", [".dockerignore", ".gcloudignore"])
def test_backend_json_is_deployed(name):
    allowed = (WEB / name).read_text(encoding="utf-8").splitlines()
    files = sorted(path.name for path in (WEB / "backend").glob("*.json"))
    assert files and [f for f in files if f"!backend/{f}" not in allowed] == []
