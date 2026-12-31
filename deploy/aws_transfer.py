"""Offline preflight by default. Explicit first import into a fresh RDS database only."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "web"), str(ROOT / "localqa")]

from backend.packages import build_tool
from backup import TABLES, archive_tables, delivery_keys
from database import MIGRATIONS, reset_sequences


class TransferError(ValueError):
    pass


def need(condition, message):
    if not condition:
        raise TransferError(message)


def digest(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def migrations():
    return {
        p.name: hashlib.sha256(p.read_text(encoding="utf-8-sig").encode()).hexdigest()
        for p in sorted(MIGRATIONS.glob("*.sql"))
    }


def assets():
    samples = ROOT / "web/public/photos/samples"
    from backend.cuts import IMAGES

    for image in IMAGES.values():
        name = image["image_url"].rsplit("/", 1)[-1]
        path = samples / name
        need(not path.is_symlink(), "Sample must be a regular file")
        yield "samples/" + name, path.read_bytes(), "image/webp"
    for tool in ("delivery", "otgyeol"):
        yield "installers/" + tool + ".zip", build_tool(ROOT, tool), "application/zip"


def files(meta):
    for name, checksum in meta["images"].items():
        need(re.fullmatch(r"[0-9a-f]{36}\.(jpg|png)", name), "Invalid photo key")
        yield (
            "photos/" + name,
            checksum,
            "image/jpeg" if name.endswith(".jpg") else "image/png",
        )
    for name, checksum in meta.get("deliveries", {}).items():
        need(re.fullmatch(r"[0-9a-f-]{36}\.zip", name), "Invalid delivery key")
        yield "deliveries/" + name, checksum, "application/zip"


def inspect_backup(z):
    meta = json.loads(z.read("manifest.json"))
    tables = archive_tables(meta, migrations())
    expected = {t + ".copy" for t in tables} | {"manifest.json"}
    if meta.get("portfolio_map"):
        expected.add("portfolio-map.csv")
        with z.open("portfolio-map.csv") as src:
            need(digest(src) == meta["portfolio_map"], "Invalid portfolio map")
    for key, checksum, kind in files(meta):
        expected.add(key)
        limit = 130_000_000 if kind == "application/zip" else 32_000_000
        need(0 < z.getinfo(key).file_size <= limit, "Invalid asset size")
        with z.open(key) as src:
            need(digest(src) == checksum, "Asset checksum mismatch")
    need(
        len(z.namelist()) == len(expected) and set(z.namelist()) == expected,
        "Duplicate or unexpected ZIP entries",
    )
    for table in tables:
        with z.open(table + ".copy") as src:
            need(sum(1 for _ in src) == meta["rows"][table], "Invalid COPY row count")
    count = sum(1 for _ in assets())
    print(
        "Verified records",
        meta["rows"],
        "deliveries",
        len(meta.get("deliveries", {})),
        "release assets",
        count,
    )
    return meta


def load_schema(db):
    need(
        db.execute("SHOW server_version_num").fetchone()[0][:2] == "17",
        "Use PostgreSQL 17",
    )
    need(
        not db.execute("SELECT to_regnamespace('ppadeon')").fetchone()[0],
        "Destination already exists. Never merge into a running database.",
    )
    role = db.execute("""SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole
         OR rolreplication OR rolbypassrls OR rolinherit)
         AND NOT EXISTS(SELECT 1 FROM pg_auth_members WHERE member=pg_roles.oid)
         FROM pg_roles WHERE rolname='ppadeon_api'""").fetchone()
    need(
        role and role[0],
        "Provision the dedicated LOGIN NOINHERIT ppadeon_api role first",
    )
    for path in sorted(MIGRATIONS.glob("*.sql")):
        ddl = path.read_text(encoding="utf-8-sig")
        # The role is pre-provisioned. Supabase-specific grant recipients do not exist on RDS.
        ddl = re.sub(r"(?im)^(?:BEGIN|COMMIT);[ \t]*$", "", ddl)
        ddl = re.sub(r"(?m)^CREATE ROLE ppadeon_api LOGIN [^;]+;", "", ddl)
        ddl = ddl.replace("FROM PUBLIC, anon, authenticated;", "FROM PUBLIC;")
        db.execute(ddl)


def load_rows(db, z, meta):
    for table in TABLES:
        if table not in meta["rows"]:
            continue  # The target schema is fresh. Pre-board archives start with no posts.
        name = sql.Identifier("ppadeon", table)
        with (
            db.cursor().copy(sql.SQL("COPY {} FROM STDIN").format(name)) as dst,
            z.open(table + ".copy") as src,
        ):
            shutil.copyfileobj(src, dst)
        count = db.execute(sql.SQL("SELECT count(*) FROM {}").format(name)).fetchone()[
            0
        ]
        need(count == meta["rows"][table], "Restored row count mismatch")
    reset_sequences(db)
    need(
        db.execute(
            "SELECT 1 FROM ppadeon.users WHERE role='admin' AND active=1 AND is_qa=0 AND pw IS NOT NULL"
        ).fetchone(),
        "No active non-QA administrator",
    )
    photos = {
        k: owner
        for k, owner, checksum in db.execute(
            "SELECT id,owner,content_digest FROM ppadeon.photos"
        )
        if not checksum or meta["images"].get(k) == checksum
    }
    need(set(photos) == set(meta["images"]), "Photo database mismatch")
    need(
        set(delivery_keys(db, "ppadeon")) == set(meta.get("deliveries", {})),
        "ZIP record mismatch",
    )
    for brand, studio, doc in db.execute("SELECT brand,studio,doc FROM ppadeon.jobs"):
        for item in doc.get("deliveries", []):
            need(
                item["brand"] == brand
                and item["studio"] == studio
                and z.getinfo("deliveries/" + item["id"] + ".zip").file_size
                == item["size"],
                "ZIP owner or size mismatch",
            )
    db.execute("""CREATE TABLE ppadeon.portfolio_sources (
        original text PRIMARY KEY REFERENCES ppadeon.photos(id),
        preview text UNIQUE NOT NULL REFERENCES ppadeon.photos(id),
        studio bigint NOT NULL REFERENCES ppadeon.users(id),
        pack text NOT NULL, shot text NOT NULL)""")
    if meta.get("portfolio_map"):
        reader = csv.reader(
            io.StringIO(z.read("portfolio-map.csv").decode("utf-8-sig"))
        )
        next(reader)
        for code, owner, _, shot, original, preview, checksum in reader:
            need(
                photos[original] == photos[preview] == int(owner)
                and meta["images"][original] == checksum,
                "Portfolio ownership mismatch",
            )
            db.execute(
                "INSERT INTO ppadeon.portfolio_sources VALUES (%s,%s,%s,%s,%s)",
                (original, preview, int(owner), code, shot),
            )
    db.execute("REVOKE ALL ON ppadeon.portfolio_sources FROM PUBLIC, ppadeon_api")
    db.execute(
        "CREATE TABLE ppadeon.transfer_history (backup_sha256 text PRIMARY KEY, migrations jsonb NOT NULL, imported_at timestamptz DEFAULT now())"
    )


def ensure_object(bucket, key, stream, mime, checksum):
    from fastapi import HTTPException

    try:
        body = bucket.open(key, mime)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        bucket.put(key, stream, mime)
        body = bucket.open(key, mime)
    try:
        h = hashlib.sha256()
        for chunk in body.iter_chunks(1024 * 1024):
            h.update(chunk)
        need(
            h.hexdigest() == checksum, "Different object at destination. No overwrite."
        )
    finally:
        body.close()


def publish_assets(bucket):
    from backend.aws_store import release_key

    for name, raw, mime in assets():
        ensure_object(
            bucket, release_key(name), raw, mime, hashlib.sha256(raw).hexdigest()
        )


def transfer(db, bucket, z, meta, checksum):
    # S3 and PostgreSQL cannot commit atomically. Publish immutable objects before DB commit.
    bucket.check()
    with db.transaction():
        db.execute("SET LOCAL lock_timeout='5s'")
        db.execute("SELECT pg_advisory_xact_lock(hashtext('ppadeon-initial-import'))")
        load_schema(db)
        load_rows(db, z, meta)
        for key, expected, mime in files(meta):
            with z.open(key) as stream:
                ensure_object(bucket, key, stream, mime, expected)
        publish_assets(bucket)
        db.execute(
            "INSERT INTO ppadeon.transfer_history(backup_sha256,migrations) VALUES(%s,%s)",
            (checksum, json.dumps(meta["migrations"])),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?")
    parser.add_argument("--sha256")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", help="database/bucket")
    parser.add_argument("--assets-only", action="store_true")
    args = parser.parse_args()
    if args.apply:
        from backend import cloud
        from backend.aws_store import database_options, store

        need(cloud.AWS, "PPA_TARGET must be aws")
        cloud.validate()
        api = conninfo_to_dict(os.environ["PPA_DATABASE_URL"])
        need(
            args.confirm == api["dbname"] + "/" + os.environ["PPA_S3_BUCKET"],
            "Check destination confirmation",
        )
    if args.assets_only:
        need(not args.archive, "Assets only does not accept an archive")
        if args.apply:
            store().check()
            publish_assets(store())
        else:
            print("Offline release assets", sum(1 for _ in assets()))
        return
    need(args.archive, "Select a verified backup ZIP")
    with args.archive.open("rb") as src:
        checksum = digest(src)
        if args.apply or args.sha256:
            need(checksum == args.sha256, "Supply the original verified backup SHA256")
        with zipfile.ZipFile(src) as z:
            meta = inspect_backup(z)
            if not args.apply:
                print("Offline only. No connection to AWS.")
                return
            dsn = os.environ["PPA_MIGRATION_URL"]
            opts = database_options(dsn, api=False)
            admin = conninfo_to_dict(dsn)
            need(
                all(admin.get(k) == api.get(k) for k in ("host", "port", "dbname")),
                "Different RDS targets",
            )
            with psycopg.connect(
                os.environ["PPA_DATABASE_URL"],
                connect_timeout=8,
                **database_options(os.environ["PPA_DATABASE_URL"], api=True),
            ) as app:
                app.execute("SELECT 1")
            with psycopg.connect(dsn, **opts, connect_timeout=8, autocommit=True) as db:
                transfer(db, store(), z, meta, checksum)
            print("Database committed. Verify the new site before switching traffic.")


if __name__ == "__main__":
    try:
        main()
    except TransferError as exc:
        raise SystemExit("Transfer stopped: " + str(exc)) from None
    except Exception as exc:  # noqa: BLE001 - Never log DSNs, COPY rows or provider errors.
        raise SystemExit(
            "Transfer stopped: "
            + type(exc).__name__
            + ". Check targets and permissions."
        ) from None
