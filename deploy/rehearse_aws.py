"""Windows QA rehearsal. Disposable loopback PostgreSQL 17 and in-process Moto only."""

import argparse
import os
import secrets
import socket
import subprocess
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import boto3
import psycopg
from aws_transfer import digest, inspect_backup, need, transfer
from backend.aws_store import S3Store
from database import BIN, HOME
from moto import mock_aws


@contextmanager
def blank_postgres():
    need(HOME.is_dir(), "Run on the Windows QA host with its protected workspace")
    with tempfile.TemporaryDirectory(prefix="restore-test-", dir=HOME) as temp:
        folder = Path(temp)
        data = folder / "pg"
        pw = folder / "secret"
        pw.write_text(secrets.token_urlsafe(32), encoding="ascii")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        def pg(name, *args):
            subprocess.run(
                [str(BIN / (name + ".exe")), "-D", str(data), *args],
                cwd=temp,
                check=True,
                stdout=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )

        pg(
            "initdb",
            "-U",
            "rehearsal",
            "--auth=scram-sha-256",
            "--pwfile=" + str(pw),
            "--encoding=UTF8",
            "--locale=C",
        )
        pg(
            "pg_ctl",
            "-l",
            str(folder / "test.log"),
            "-o",
            f"-h 127.0.0.1 -p {port}",
            "-w",
            "start",
        )
        try:
            with psycopg.connect(
                host="127.0.0.1",
                hostaddr="127.0.0.1",
                port=port,
                dbname="postgres",
                user="rehearsal",
                password=pw.read_text(),
                autocommit=True,
                connect_timeout=5,
            ) as db:
                need(
                    Path(db.execute("SHOW data_directory").fetchone()[0]).resolve()
                    == data.resolve(),
                    "Unexpected PostgreSQL target",
                )
                db.execute("CREATE ROLE ppadeon_api LOGIN NOINHERIT")
                yield db
        finally:
            pg("pg_ctl", "-m", "fast", "-w", "stop")


def check_restored_api(db, objects):
    """Use the actual API login against the disposable cluster, without an RDS connection."""
    from fastapi.testclient import TestClient
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    password = secrets.token_urlsafe(32)
    db.execute(
        sql.SQL("ALTER ROLE ppadeon_api PASSWORD {}").format(sql.Literal(password))
    )
    dsn = make_conninfo(
        host="127.0.0.1",
        hostaddr="127.0.0.1",
        port=db.info.port,
        dbname="postgres",
        user="ppadeon_api",
        password=password,
    )
    env = {
        "PPA_TARGET": "aws",
        "PPA_PUBLIC_URL": "https://offline.invalid",
        "PPA_DATABASE_URL": dsn,
        "PPA_RELEASE": "rehearsal",
        "PPA_ADMIN_IPS": "192.0.2.1",
        "AWS_REGION": "us-east-1",
        "PPA_S3_BUCKET": objects.args["Bucket"],
        "PPA_AWS_ACCOUNT": "123456789012",
    }
    with (
        patch.dict(os.environ, env),
        patch("backend.aws_store.store", return_value=objects),
        patch(
            "backend.aws_store.database_options", return_value={"sslmode": "disable"}
        ),
    ):
        import server
        from backend import cloud

        need(cloud.AWS and cloud.ORIGIN == env["PPA_PUBLIC_URL"], "Wrong test mode")
        with TestClient(server.app, base_url=cloud.ORIGIN) as client:
            need(
                client.get("/api/health").json().get("storage") == "s3", "Wrong storage"
            )
            studios = client.get("/api/state").json()["studios"]
            need(
                client.get("/photos/samples/M08_01_main.webp").status_code == 200,
                "Guide photo",
            )
            for studio in studios:
                path = studio["cover"]
                need(
                    path.startswith("/api/photo/")
                    and client.get(path).status_code == 200,
                    "Cover mismatch",
                )
            private = db.execute(
                "SELECT id FROM ppadeon.photos WHERE public=0 LIMIT 1"
            ).fetchone()
            if private:
                need(
                    client.get("/api/photo/" + private[0]).status_code == 403,
                    "Private photo exposed",
                )
            need(
                client.get("/api/studio/tools/delivery").status_code == 403,
                "Installer exposed",
            )
            print(
                "Restored API verified",
                len(studios),
                "studio covers and anonymous access rules",
            )


@mock_aws
@patch(
    "botocore.httpsession.URLLib3Session.send",
    side_effect=AssertionError("No network in rehearsal"),
)
def rehearse(path, _network):
    os.environ["PPA_RELEASE"] = "rehearsal"
    client = boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        endpoint_url="https://s3.amazonaws.com",
    )
    bucket = "ppadeon-offline-test"
    client.create_bucket(Bucket=bucket)
    client.put_public_access_block(
        Bucket=bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    client.put_bucket_versioning(
        Bucket=bucket, VersioningConfiguration={"Status": "Enabled"}
    )
    objects = S3Store(client, bucket, "123456789012")
    with path.open("rb") as stream:
        checksum = digest(stream)
        with zipfile.ZipFile(stream) as archive:
            meta = inspect_backup(archive)
            with blank_postgres() as db:
                transfer(db, objects, archive, meta, checksum)
                check_restored_api(db, objects)
                need(
                    len(list(objects.photos())) == len(meta["images"]),
                    "S3 object mismatch",
                )
                print(
                    "Verified original/preview pairs",
                    db.execute(
                        "SELECT count(*) FROM ppadeon.portfolio_sources"
                    ).fetchone()[0],
                )
                with db.transaction():
                    db.execute("SET LOCAL ROLE ppadeon_api")
                    for table in ("users", "jobs", "photos", "questions", "chat_turns", "project_messages"):
                        need(
                            db.execute(
                                f"SELECT count(*) FROM ppadeon.{table}"
                            ).fetchone()[0]
                            == meta["rows"][table],
                            "Unexpected application grants",
                        )
                    need(
                        not db.execute("SELECT 1 FROM ppadeon.sessions").fetchone(),
                        "Session copied",
                    )
                try:
                    transfer(db, objects, archive, meta, checksum)
                except ValueError as exc:
                    need(
                        "Destination already exists" in str(exc),
                        "Unexpected retry result",
                    )
                else:
                    raise RuntimeError("Refused to protect existing DB")
    print(
        "PASS isolated PostgreSQL restore, S3 byte checks, permissions and overwrite protection"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    rehearsal = parser.parse_args()
    rehearse(rehearsal.archive)
