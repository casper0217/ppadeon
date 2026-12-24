import json
import sys
from contextlib import closing
from pathlib import Path

from PIL import Image
from test_policy import env as demo_env  # noqa: F401


def test_cli_resubmits_only_rejected_cut(demo_env, tmp_path, monkeypatch, capsys):  # noqa: F811
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from agent import deliver

    core, client = demo_env
    job = {
        "status": "수정 요청",
        "cuts": ["정면", "후면"],
        "events": [{}],
        "samples": [],
        "files": [
            [{"result": "승인", "photo": "front"}],
            [{"result": "반려", "photo": "old-back"}],
        ],
    }
    with closing(core.connect()) as db, db:
        db.execute(
            "INSERT INTO jobs(brand,studio,doc) VALUES(9,1,?)", (core.encode(job),)
        )

    photo = tmp_path / "후면 수정본.png"
    Image.new("RGB", (32, 48), "blue").save(photo)
    monkeypatch.setattr(deliver.httpx, "Client", lambda **options: client())
    command = ["deliver", "--job-id", "1", "--demo-studio", "1"]
    monkeypatch.setattr(sys, "argv", [*command, "--list-cuts"])
    assert deliver.main() == 0
    assert json.loads(capsys.readouterr().out)["cuts"] == {"2": "후면"}

    monkeypatch.setattr(sys, "argv", [*command, "--cut", "1", str(photo)])
    assert deliver.main() == 1
    with closing(core.connect()) as db:
        assert db.execute("SELECT count(*) FROM photos").fetchone()[0] == 0

    monkeypatch.setattr(sys, "argv", [*command, "--cut", "2", str(photo)])
    assert deliver.main() == 0
    brand = client(9)
    saved = brand.get("/api/state").json()["jobs"][0]
    assert saved["status"] == "납품 검수"
    assert saved["files"][0] == job["files"][0]
    assert saved["files"][1][0] == job["files"][1][0]
    assert saved["files"][1][1]["result"] == "대기"
    assert brand.get(saved["files"][1][1]["photo"]).content == photo.read_bytes()
