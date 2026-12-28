"""Seed only the fictional catalog. Dry run unless --apply is provided."""
import json
import sys
from pathlib import Path
from runpy import run_path

from setup_supabase import ROOT, parse_connection, psycopg, setting, setup_values


def catalog(extras=None):
    folder = ROOT / "data/studios"
    data = json.loads((folder / "studios.json").read_text("utf-8"))
    errors, duplicates = run_path(str(folder / "validate.py"))["check"](data)
    if errors or duplicates:
        raise ValueError("Check data/studios/validate.py")
    demo = run_path(str(ROOT / "web/backend/demo_catalog.py"))
    profiles = {uid: profile for uid, _, profile in demo["profiles"]()}
    rows = []
    for index, item in enumerate(data["studios"]):
        p = profiles[item["demoId"]]
        if item["categories"] != p["categories"] or not item["isFictional"]:
            raise ValueError("Check category and image mapping")
        rows.append(dict(p, name=item["name"], city=item["region"], bio=item["bio"],
                         services=item["services"], price=min(s["price"] for s in item["services"]),
                         code=item["id"], id=-item["demoId"], days=3 + index % 5, minimum=1))

    if extras is None:
        extras = json.loads((folder / "preview.json").read_text("utf-8"))
    for item in extras:
        if item.get("isFictional") is not True or item["id"] >= -1000:
            raise ValueError("Use reserved preview IDs")
        images = ["/photos/samples/" + shot + ".webp" for shot in item["samples"]]
        cats = item["categories"]
        if len(images) != len(cats) or any(c not in demo["CATEGORIES"] + demo["CLOTHING"] for c in cats):
            raise ValueError("Invalid samples")
        services = [dict(specialty=k, unit="컷", price=v) for k, v in item["rates"].items()]
        rows.append(dict(id=item["id"], code="preview" + str(item["id"]), name=item["name"],
                         city=item["city"], categories=cats, category=cats[0], bio=item["bio"],
                         minimum=item["minimum"], days=item["days"], services=services,
                         price=min(s["price"] for s in services), cover=images[0], gallery=images[1:],
                         workCategories=cats, workShots=item["shots"]))
    for field in ("name", "id", "code"):
        if len({r[field] for r in rows}) != len(rows):
            raise ValueError("Duplicate " + field)
    public = (ROOT / "web/public/photos").resolve()
    for r in rows:
        for src in [r["cover"], *r["gallery"]]:
            path = (ROOT / "web/public" / src.lstrip("/")).resolve()
            if not path.is_relative_to(public) or not path.is_file():
                raise ValueError("Missing local image")
        if r["price"] <= 0 or min(r["minimum"], r["days"]) <= 0 or len(r["bio"]) > 300:
            raise ValueError("Invalid studio details")
        r["isFictional"] = True
    return sorted(rows, key=lambda r: r["id"] > -1000)


def seed(db, rows):
    db.execute("SET LOCAL lock_timeout='5s'")
    db.execute("SET LOCAL statement_timeout='30s'")
    db.execute("CREATE SCHEMA IF NOT EXISTS ppadeon_preview")
    db.execute("REVOKE ALL ON SCHEMA ppadeon_preview FROM PUBLIC,anon,authenticated")
    db.execute("GRANT USAGE ON SCHEMA ppadeon_preview TO ppadeon_api")
    db.execute("""CREATE TABLE IF NOT EXISTS ppadeon_preview.studios(
      code text PRIMARY KEY, position integer NOT NULL, profile jsonb NOT NULL,
      CHECK (profile @> '{"isFictional":true}' AND (profile->>'id')::integer < 0),
      CHECK (profile->>'code' = code))""")
    db.execute("REVOKE ALL ON ppadeon_preview.studios FROM PUBLIC,anon,authenticated,ppadeon_api")
    db.execute("GRANT SELECT ON ppadeon_preview.studios TO ppadeon_api")
    db.execute("ALTER TABLE ppadeon_preview.studios ENABLE ROW LEVEL SECURITY")
    if not db.execute("""SELECT 1 FROM pg_policies WHERE schemaname='ppadeon_preview'
        AND tablename='studios' AND policyname='read_examples'""").fetchone():
        db.execute("""CREATE POLICY read_examples ON ppadeon_preview.studios FOR SELECT
                    TO ppadeon_api USING (profile @> '{"isFictional":true}')""")
    with db.cursor() as cur:
        cur.executemany("""INSERT INTO ppadeon_preview.studios(code,position,profile) VALUES(%s,%s,%s)
            ON CONFLICT(code) DO UPDATE SET position=excluded.position,profile=excluded.profile
            WHERE studios.profile IS DISTINCT FROM excluded.profile OR studios.position <> excluded.position""",
            [(r["code"], i, json.dumps(r, ensure_ascii=False)) for i, r in enumerate(rows)])
    if db.execute("SELECT count(*) FROM ppadeon_preview.studios").fetchone()[0] != len(rows):
        raise ValueError("Unexpected catalog entries")


if __name__ == "__main__":
    rows = catalog()
    print("Validated fictional profiles:", len(rows))
    if sys.argv[1:] == ["--apply"]:
        ref = setting("SUPABASE_PROJECT_REF", r"[a-z0-9]{20}")
        vals = setup_values((ROOT / ".env").read_text("utf-8-sig"))
        host, pw = parse_connection(vals[0], ref, vals[1])
        try:
            with psycopg.connect(host=host, port=5432, dbname="postgres", user="postgres."+ref,
                    password=pw, sslmode="verify-full", connect_timeout=12, prepare_threshold=None,
                    sslrootcert=str(ROOT / "web/backend/prod-ca-2021.crt")) as db:
                if not db.execute("SELECT to_regclass('ppadeon.chat_turns')").fetchone()[0]:
                    raise ValueError("Missing base schema")
                seed(db, rows)
        except Exception as exc:
            raise SystemExit(f"Seed failed: {type(exc).__name__} {getattr(exc, 'sqlstate', '')}") from None
        print("Applied ppadeon_preview.studios")
