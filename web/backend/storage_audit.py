"""Read-only comparison of approved photo references and backing storage."""

import argparse
import json
import sqlite3
import stat
import sys
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import cloud, storage

PHOTO_PREFIX = "/api/photo/"
DEFAULT_MIN_AGE = 900


def read_catalog(db):
    registered = {row["id"] for row in db.execute("SELECT id FROM photos")}
    referenced = set()
    approvals = []
    invalid = []
    for row in db.execute("SELECT id, doc FROM jobs ORDER BY id"):
        doc = json.loads(row["doc"]) if isinstance(row["doc"], str) else row["doc"]
        groups = [("sample", None, "샘플 승인", doc.get("samples", []))]
        groups.extend(
            ("delivery", index, "승인", versions)
            for index, versions in enumerate(doc.get("files", []))
        )
        for kind, index, approval, versions in groups:
            for version, item in enumerate(versions, start=1):
                path = item.get("photo")
                key = ""
                if isinstance(path, str) and path.startswith(PHOTO_PREFIX):
                    key = path.removeprefix(PHOTO_PREFIX)
                valid = storage.PHOTO_KEY.fullmatch(key)
                if valid:
                    referenced.add(key)
                if item.get("result") != approval:
                    continue
                location = {
                    "jobId": row["id"],
                    "kind": kind,
                    "cutIndex": index,
                    "version": version,
                }
                if valid:
                    approvals.append({**location, "key": key})
                else:
                    invalid.append(location)
    return registered, referenced, approvals, invalid


def local_objects(folder: Path) -> dict[str, float]:
    objects = {}
    for entry in folder.iterdir():
        if not storage.PHOTO_KEY.fullmatch(entry.name):
            continue
        try:
            metadata = entry.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(metadata.st_mode):
            objects[entry.name] = metadata.st_mtime
    return objects


def storage_timestamp(item: dict) -> float | None:
    value = item.get("updated_at") or item.get("created_at")
    if not isinstance(value, str):
        return None
    try:
        timestamp = datetime.fromisoformat(value)
        return timestamp.timestamp() if timestamp.tzinfo is not None else None
    except (ValueError, OverflowError, OSError):
        return None


def audit(args: argparse.Namespace) -> dict:
    snapshot_started = time.time()
    if args.mode == "local":
        uri = args.db.resolve(strict=True).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only = ON")
            db.execute("BEGIN")
            registered, referenced, approvals, invalid = read_catalog(db)
        objects = local_objects(args.storage_dir)
        scope = {"mode": "local"}
    else:
        if not cloud.remote_storage() or (args.mode == "aws") != cloud.AWS:
            raise RuntimeError("Storage provider does not match the selected mode")
        with cloud.transaction(read_only=True) as db:
            registered, referenced, approvals, invalid = read_catalog(db)
        storage.check_bucket()
        objects = {
            item["name"]: storage_timestamp(item)
            for item in storage.list_root_objects()
            if storage.PHOTO_KEY.fullmatch(item["name"])
        }
        scope = {"mode": args.mode, "bucket": storage.bucket_name()}

    missing = [
        {**item, "hasPhotoRecord": item["key"] in registered}
        for item in approvals
        if item["key"] not in objects
    ]
    orphan_candidates = []
    deferred = []
    cutoff = snapshot_started - args.min_age_seconds
    for key in sorted(objects.keys() - registered):
        item = {"key": key, "hasProjectReference": key in referenced}
        updated_at = objects[key]
        if updated_at is None or updated_at > cutoff:
            reason = "unknown_age" if updated_at is None else "recent_object"
            deferred.append({**item, "reason": reason})
        else:
            orphan_candidates.append(item)
    return {
        **scope,
        "scannedPhotoRecords": len(registered),
        "scannedObjects": len(objects),
        "approvedWithoutFile": missing,
        "fileWithoutPhotoRecord": orphan_candidates,
        "deferredObjects": deferred,
        "invalidApprovalReferences": invalid,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-age-seconds", type=int, default=DEFAULT_MIN_AGE)
    modes = parser.add_subparsers(dest="mode", required=True)
    local = modes.add_parser("local", help="SQLite and an existing local photo folder")
    local.add_argument("--db", type=Path, required=True)
    local.add_argument("--storage-dir", type=Path, required=True)
    modes.add_parser("aws", help="RDS and private S3")
    modes.add_parser("supabase", help="explicitly configured PostgreSQL and private Storage")
    args = parser.parse_args(argv)
    if args.min_age_seconds < 0:
        parser.error("--min-age-seconds must be nonnegative")
    try:
        result = audit(args)
    except Exception as exc:
        # Driver and provider exceptions can contain connection details.
        print(
            f"점검을 완료하지 못했습니다 ({type(exc).__name__}). DB와 저장소 설정을 확인해 주세요.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    findings = ("approvedWithoutFile", "fileWithoutPhotoRecord", "invalidApprovalReferences")
    return int(any(result[k] for k in findings))


if __name__ == "__main__":
    raise SystemExit(main())
