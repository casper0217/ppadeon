"""Private S3 access. Keys are generated on the server, never supplied as paths."""

import base64
import hashlib
import os
import re
from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException

SAMPLE = (
    r"[AKMOPW][0-9]{2}_(?:01_main|02_alternate|03_detail|04_styled|05_campaign|(?:GH|HA|MD|MN)_[0-9]{3})\.webp"
)
ZIP = "application/zip"
TYPES = {
    r"photos/[0-9a-f]{36}\.jpg": "image/jpeg",
    r"photos/[0-9a-f]{36}\.png": "image/png",
    r"deliveries/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.zip": ZIP,
    r"releases/[a-z0-9-]{1,48}/installers/(?:otgyeol|delivery)\.zip": ZIP,
    r"releases/[a-z0-9-]{1,48}/samples/" + SAMPLE: "image/webp",
}


def admin_ips():
    return {
        str(ip_address(value.strip()))
        for value in os.environ["PPA_ADMIN_IPS"].split(",")
    }


def validate_config():
    for key, pattern in (
        ("PPA_S3_BUCKET", r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]"),
        ("PPA_AWS_ACCOUNT", r"[0-9]{12}"),
        ("PPA_RELEASE", r"[a-z0-9-]{1,48}"),
        ("AWS_REGION", r"[a-z]{2}-[a-z]+-\d"),
    ):
        if not re.fullmatch(pattern, os.getenv(key, "")):
            raise RuntimeError("Invalid AWS setting: " + key)
    incompatible = (
        "K_SERVICE",
        "PPA_LOCAL_QA_FILE",
        "AWS_ENDPOINT_URL",
        "AWS_ENDPOINT_URL_S3",
        "PPA_LAN_HOSTS",
    )
    modes = (
        "PPA_SUPPORT_SUPABASE_TEST",
        "PPA_DEMO",
        "PPA_LOCAL_POSTGRES",
        "PPA_DEMO_POSTGRES",
    )
    if (
        not admin_ips()
        or any(os.getenv(k) for k in incompatible)
        or any(os.getenv(k) == "1" for k in modes)
        or os.getenv("PPA_ADMIN_OPS", "1") != "1"
    ):
        raise RuntimeError("Do not mix AWS production, QA or demo settings")


def database_options(dsn, *, api):
    from psycopg import Error
    from psycopg.conninfo import conninfo_to_dict

    try:
        info = conninfo_to_dict(dsn)
        if (
            set(info) - {"user", "password", "host", "dbname", "port"}
            or not info.get("password")
            or not info.get("dbname")
            or not info.get("user")
            or (info["user"] == "ppadeon_api") != api
            or not re.fullmatch(
                r"[a-z0-9.-]+[.]"
                + re.escape(os.environ["AWS_REGION"])
                + r"[.]rds[.]amazonaws[.]com",
                info["host"],
            )
        ):
            raise ValueError
        ca = Path(os.environ["PPA_DB_CA"])
        if not ca.is_file():
            raise ValueError
    except (ValueError, TypeError, KeyError, OSError, Error):
        raise RuntimeError("Check RDS endpoint, database role and CA file") from None
    return {"sslmode": "verify-full", "sslrootcert": str(ca), "gssencmode": "disable"}


def release_key(path):
    return f"releases/{os.environ['PPA_RELEASE']}/{path}"


def validate(key, mime):
    if not any(
        mime == kind and re.fullmatch(pattern, key) for pattern, kind in TYPES.items()
    ):
        raise HTTPException(404, "잘못된 파일 경로입니다.")


def digest64(raw):
    return base64.b64encode(hashlib.sha256(raw).digest()).decode("ascii")


class S3Store:
    def __init__(self, client, bucket, owner):
        self.client = client
        self.args = {"Bucket": bucket, "ExpectedBucketOwner": owner}

    def check(self):
        block = self.client.get_public_access_block(**self.args)[
            "PublicAccessBlockConfiguration"
        ]
        keys = (
            "BlockPublicAcls",
            "IgnorePublicAcls",
            "BlockPublicPolicy",
            "RestrictPublicBuckets",
        )
        if not all(block.get(k) is True for k in keys):
            raise RuntimeError("Enable all bucket-level S3 public access blocks")
        if self.client.get_bucket_versioning(**self.args).get("Status") != "Enabled":
            raise RuntimeError("Enable S3 versioning")

    def put(self, key, raw, mime):
        validate(key, mime)
        if isinstance(raw, bytes):
            checksum = digest64(raw)
        else:
            raw.seek(0)
            checksum = base64.b64encode(
                hashlib.file_digest(raw, "sha256").digest()
            ).decode("ascii")
            raw.seek(0)
        try:
            self.client.put_object(
                **self.args,
                Key=key,
                Body=raw,
                ContentType=mime,
                ChecksumSHA256=checksum,
                IfNoneMatch="*",
                ServerSideEncryption="AES256",
            )
        except (BotoCoreError, ClientError, OSError):
            # Never overwrite a prior write, even after a lost reply.
            raise HTTPException(503, "S3 파일 저장을 확인할 수 없습니다.") from None

    def open(self, key, mime, *, size=None):
        validate(key, mime)
        try:
            response = self.client.get_object(
                **self.args, Key=key, ChecksumMode="ENABLED"
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
                raise HTTPException(404, "파일을 찾을 수 없습니다.") from None
            raise HTTPException(503, "S3 조회 실패") from None
        except BotoCoreError:
            raise HTTPException(503, "저장소에 연결할 수 없습니다.") from None
        body = response["Body"]
        length = response["ContentLength"]
        if (
            response["ContentType"] != mime
            or (size is not None and length != size)
            or length > (130_000_000 if mime == ZIP else 32_000_000)
        ):
            body.close()
            raise HTTPException(502, "저장된 파일 정보가 일치하지 않습니다.")
        return body

    def read(self, key, mime):
        body = self.open(key, mime)
        try:
            return body.read()
        except (BotoCoreError, OSError):
            raise HTTPException(503, "파일을 불러오지 못했습니다.") from None
        finally:
            body.close()

    def remove_photo(self, name):
        if not re.fullmatch(r"[0-9a-f]{36}\.(jpg|png)", name):
            raise ValueError("Invalid photo")
        try:
            self.client.delete_object(**self.args, Key="photos/" + name)
        except (ClientError, BotoCoreError):
            raise HTTPException(503, "사진 정리에 실패했습니다.") from None

    def photos(self):
        pages = self.client.get_paginator("list_objects_v2")
        for page in pages.paginate(**self.args, Prefix="photos/"):
            for obj in page.get("Contents", []):
                yield {
                    "name": obj["Key"].removeprefix("photos/"),
                    "created_at": obj["LastModified"].isoformat(),
                }


@lru_cache(maxsize=1)
def store():
    validate_config()
    client = boto3.client(
        "s3",
        region_name=os.environ["AWS_REGION"],
        config=Config(
            connect_timeout=5,
            read_timeout=45,
            ignore_configured_endpoint_urls=True,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )
    return S3Store(client, os.environ["PPA_S3_BUCKET"], os.environ["PPA_AWS_ACCOUNT"])
