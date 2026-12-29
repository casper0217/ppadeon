"""Isolated loopback demo for the local studio delivery prototype."""

import os
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

import uvicorn
from PIL import Image, ImageDraw

WEB = Path(__file__).resolve().parents[1] / "web"
DATA = WEB / "data" / "delivery-preview"
for name in list(os.environ):
    if (
        name.startswith(("PPA_", "OPENAI_", "GOOGLE_", "SUPABASE_", "GEMINI_"))
        or name == "K_SERVICE"
    ):
        os.environ.pop(name)
os.environ.update(PPA_ZIP_PREVIEW="1", PPA_DEMO="1", PPA_DATA=str(DATA))
sys.path.insert(0, str(WEB))


def seed():
    from backend import core

    key = "a" * 36 + ".png"
    sample = DATA / "delivery-sample.zip"
    with zipfile.ZipFile(sample, "w") as z:
        for label, fill in [("front", "#527696"), ("back", "#36567a")]:
            im = Image.new("RGB", (640, 720), "#f2f5fb")
            draw = ImageDraw.Draw(im)
            draw.polygon(
                [
                    (210, 135),
                    (260, 120),
                    (320, 155),
                    (380, 120),
                    (430, 135),
                    (535, 255),
                    (460, 320),
                    (435, 292),
                    (435, 570),
                    (205, 570),
                    (205, 292),
                    (180, 320),
                    (105, 255),
                ],
                fill,
            )
            if label == "front":
                draw.rounded_rectangle((355, 254, 408, 319), radius=8, fill="#84a0b9")
            im.save(DATA / key)
            z.write(DATA / key, label + ".png")
    with core.transaction() as db:
        if db.execute("SELECT id FROM jobs LIMIT 1").fetchone():
            return
        brand, studio = ["모노 브랜드", "스튜디오 온도"]
        due = (date.today() + timedelta(days=7)).isoformat()
        for i, name in enumerate(
            ["코튼 티셔츠 · ZIP 납품 체험", "린넨 셔츠 · 수정본 체험"], 1
        ):
            details = [
                {
                    "productId": "product1",
                    "product": "셔츠",
                    "id": f"cut{k}",
                    "view": v,
                    "sequence": 1,
                }
                for k, v in enumerate(["정면", "후면"], 1)
            ]
            doc = {
                "title": name,
                "brand": brand,
                "studio": studio,
                "sid": 1,
                "status": "본 촬영",
                "cuts": ["셔츠 · 정면 1", "셔츠 · 후면 1"],
                "cutDetails": details,
                "samples": [{"result": "샘플 승인", "photo": "/api/photo/" + key}],
                "files": [[], []],
                "criteria": "정면과 후면을 같은 크기로 맞춰 주세요.",
                "budget": "80,000원",
                "returnState": "반환 불필요",
                "quotes": [],
                "sample": str(date.today()),
                "shoot": str(date.today()),
                "due": due,
                "events": [
                    {
                        "time": str(date.today()),
                        "by": brand,
                        "status": "샘플 승인",
                        "note": "",
                    },
                    {
                        "time": str(date.today()),
                        "by": studio,
                        "status": "본 촬영",
                        "note": "",
                    },
                ],
            }
            if i == 2:
                key = "b" * 36 + ".png"
                (DATA / key).write_bytes((DATA / ("a" * 36 + ".png")).read_bytes())
                doc["samples"][0]["photo"] = "/api/photo/" + key
            db.execute(
                "INSERT INTO jobs(id,brand,studio,doc) VALUES(?,9,1,?)",
                (i, core.encode(doc)),
            )
            db.execute(
                "INSERT INTO photos(id,owner,job,public) VALUES(?,1,?,0)", (key, i)
            )


if __name__ == "__main__":
    from server import app

    if not (WEB / "build/zip-preview/index.html").exists():
        raise SystemExit("Build the local preview first")
    seed()
    uvicorn.run(app, host="127.0.0.1", port=8716, access_log=False, proxy_headers=False)
