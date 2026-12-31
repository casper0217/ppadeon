"""Portable QA backup. Restore only to an empty QA database with matching migrations."""

import hashlib
import json
import shutil
import sys
import zipfile
from uuid import UUID
from datetime import datetime
from pathlib import Path

from database import HOME, MEDIA, connect, reset_sequences
from psycopg import sql

# Short-lived login credentials, sessions and failed attempts are not portable.
TABLES = (
    "users",
    "companies",
    "social_accounts",
    "jobs",
    "shoot_posts",
    "shoot_bids",
    "project_messages",
    "photos",
    "bookmarks",
    "logs",
    "inquiries",
    "questions",
    "support_request_receipts",
    "chat_turns",
    "preview_visibility",
)


def migrations(db):
    return dict(db.execute("SELECT name, digest FROM public.localqa_migrations"))


def archive_tables(meta, current):
    """The immediately preceding format has no board. All other SQL must match."""
    board = "20261231000100_shoot_board.sql"
    tables = TABLES
    if board in current and board not in meta["migrations"]:
        current = {k: v for k, v in current.items() if k != board}
        tables = tuple(t for t in TABLES if t not in ("shoot_posts", "shoot_bids"))
    if current != meta["migrations"] or set(meta["rows"]) != set(tables):
        raise ValueError("Backup tables or migration versions differ")
    return tables


def delivery_keys(db, schema):
    for (doc,) in db.execute(sql.SQL("SELECT doc FROM {}.jobs").format(sql.Identifier(schema))):
        if isinstance(doc, str):
            doc = json.loads(doc)
        for item in doc.get("deliveries", []):
            key = UUID(item["id"])
            if key.version != 4 or str(key) != item["id"]:
                raise ValueError("Invalid delivery ID")
            yield f"{key}.zip"


def write_backup():
    folder = HOME / "backups"
    folder.mkdir(exist_ok=True)
    dest = folder / datetime.now().strftime("qa-%Y%m%d-%H%M%S.zip")
    tmp = dest.with_suffix(".partial")
    with connect() as db, zipfile.ZipFile(tmp, "x", allowZip64=True) as out:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        meta = {"migrations": migrations(db), "rows": {}, "images": {}}
        for table in TABLES:
            query = sql.SQL("COPY ppadeon.{} TO STDOUT").format(sql.Identifier(table))
            with db.cursor().copy(query) as data, out.open(table + ".copy", "w") as f:
                for chunk in data:
                    f.write(chunk)
            meta["rows"][table] = db.execute(
                sql.SQL("SELECT count(*) FROM ppadeon.{}").format(sql.Identifier(table))
            ).fetchone()[0]
        for (key,) in db.execute("SELECT id FROM ppadeon.photos"):
            check_key(key)
            raw = (MEDIA / key).read_bytes()
            meta["images"][key] = hashlib.sha256(raw).hexdigest()
            out.writestr("photos/" + key, raw)
        meta["deliveries"] = {}
        for key in delivery_keys(db, "ppadeon"):
            path = MEDIA / "deliveries" / key
            with path.open("rb") as stream:
                meta["deliveries"][key] = hashlib.file_digest(stream, "sha256").hexdigest()
            out.write(path, "deliveries/" + key)
        mapping = HOME / "portfolio-map.csv"
        if mapping.is_file() and not mapping.is_symlink():
            raw = mapping.read_bytes()
            meta["portfolio_map"] = hashlib.sha256(raw).hexdigest()
            out.writestr("portfolio-map.csv", raw)
        out.writestr("manifest.json", json.dumps(meta))
    check(tmp)
    tmp.rename(dest)
    print("Verified backup:", dest)
    with dest.open("rb") as src:
        print("SHA256:", hashlib.file_digest(src, "sha256").hexdigest())
    return dest


def check_key(key):
    import re

    if not re.fullmatch("[0-9a-f]{36}[.](jpg|png)", key):
        raise ValueError("Invalid image key")


def check(path, restore=False):
    with zipfile.ZipFile(path) as data, connect() as db:
        meta = json.loads(data.read("manifest.json"))
        tables = archive_tables(meta, migrations(db))
        if data.testzip():
            raise ValueError("Damaged backup or mismatched migrations")
        if "portfolio_map" in meta:
            raw = data.read("portfolio-map.csv")
            if hashlib.sha256(raw).hexdigest() != meta["portfolio_map"]:
                raise ValueError("Portfolio map mismatch")
            if restore and (HOME / "portfolio-map.csv").exists():
                raise ValueError("Refusing to overwrite portfolio map")
        if restore and any(MEDIA.iterdir()):
            raise ValueError("Restore needs an empty photos directory")
        for table in TABLES:
            name = sql.Identifier("ppadeon" if restore else "pg_temp", table)
            if not restore:
                db.execute(
                    sql.SQL(
                        "CREATE TEMP TABLE {} AS SELECT * FROM {} WITH NO DATA"
                    ).format(sql.Identifier(table), sql.Identifier("ppadeon", table))
                )
            elif db.execute(
                sql.SQL("SELECT 1 FROM {} LIMIT 1").format(name)
            ).fetchone():
                raise ValueError("Never restore over a populated QA database")
            if table not in tables:
                continue
            with (
                db.cursor().copy(sql.SQL("COPY {} FROM STDIN").format(name)) as dst,
                data.open(table + ".copy") as f,
            ):
                shutil.copyfileobj(f, dst)
            if (
                db.execute(sql.SQL("SELECT count(*) FROM {}").format(name)).fetchone()[
                    0
                ]
                != meta["rows"][table]
            ):
                raise ValueError("Row count mismatch")
        photos = "ppadeon.photos" if restore else "pg_temp.photos"
        refs = {k for (k,) in db.execute("SELECT id FROM " + photos)}
        if refs != set(meta["images"]):
            raise ValueError("Photo reference mismatch")
        for key in refs:
            check_key(key)
            raw = data.read("photos/" + key)
            if hashlib.sha256(raw).hexdigest() != meta["images"][key]:
                raise ValueError("Photo contents mismatch")
        packages = set(delivery_keys(db, "ppadeon" if restore else "pg_temp"))
        if packages != set(meta.get("deliveries", {})):
            raise ValueError("Delivery references mismatch")
        for key in packages:
            with data.open("deliveries/" + key) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != meta["deliveries"][key]:
                    raise ValueError("Delivery contents mismatch")
        if restore:
            reset_sequences(db)
            if "portfolio_map" in meta:
                with (HOME / "portfolio-map.csv").open("xb") as dst:
                    dst.write(data.read("portfolio-map.csv"))
            if packages:
                (MEDIA / "deliveries").mkdir()
                for key in packages:
                    with data.open("deliveries/" + key) as src, (MEDIA / "deliveries" / key).open("xb") as dst:
                        shutil.copyfileobj(src, dst)
            for key in refs:
                with (MEDIA / key).open("xb") as dest:
                    dest.write(data.read("photos/" + key))
        else:
            db.rollback()
        print(
            "QA records:",
            meta["rows"]["users"],
            "jobs:",
            meta["rows"]["jobs"],
            "photos:",
            len(refs),
        )


if __name__ == "__main__":
    if len(sys.argv) == 1:
        write_backup()
    elif len(sys.argv) == 3 and sys.argv[1] in ("check", "restore"):
        check(Path(sys.argv[2]), sys.argv[1] == "restore")
    else:
        raise SystemExit("Use backup.py [check|restore file.zip]")
