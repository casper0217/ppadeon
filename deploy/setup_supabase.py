"""One-time interactive setup for a new Supabase project. Never print secret values."""

import argparse
import re
import secrets
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from urllib.parse import quote, unquote, urlsplit

import httpx
import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
BUCKET = "ppadeon-photos"
GCLOUD = shutil.which("gcloud") or str(
    ROOT / "web/.tools/google-cloud-sdk/bin/gcloud.cmd"
)


def setting(key, pattern):
    matches = re.findall(
        r"(?m)^" + key + r"=([a-z0-9-]+)\s*$", (ROOT / ".env").read_text("utf-8-sig")
    )
    if len(matches) != 1 or not re.fullmatch(pattern, matches[0]):
        raise ValueError(key)
    return matches[0]


def parse_connection(uri, ref, password):
    placeholders = ("[YOUR-PASSWORD]", "[YOUR-DATABASE-PASSWORD]")
    uri = uri.strip()
    for placeholder in placeholders:
        uri = uri.replace(":" + placeholder + "@", ":@")
    target = urlsplit(uri)
    if not (
        target.scheme in {"postgres", "postgresql"}
        and target.username == "postgres." + ref
        and target.hostname
        and re.fullmatch(r"aws-\d+-[a-z0-9-]+\.pooler\.supabase\.com", target.hostname)
        and target.port in (5432, 6543)
        and target.path == "/postgres"
    ):
        raise ValueError("URI")
    password = password or unquote(target.password or "")
    if not password or password in placeholders:
        raise ValueError("password")
    return target.hostname, password


def configure(project, ref, values, progress):
    uri, password, key, admin = values
    progress("Session pooler URI와 비밀번호, 서버 키, 관리자 암호 확인")
    host, password = parse_connection(uri, ref, password)
    key = key.strip()
    if not key.startswith("sb_secret_") or len(admin.strip()) < 12:
        raise ValueError("credentials")
    progress("Supabase Storage 키와 비공개 버킷 확인")
    with httpx.Client(
        base_url=f"https://{ref}.supabase.co/storage/v1/",
        headers={"apikey": key},
        timeout=20,
    ) as storage:
        existing = storage.get("bucket").raise_for_status().json()
        bucket = next((b for b in existing if b["id"] == BUCKET), None)
        if bucket is not None and bucket["public"] is not False:
            raise ValueError("public")
        progress("Supabase DB 연결 및 새 프로젝트 여부 확인")
        with psycopg.connect(
            host=host,
            port=5432,
            dbname="postgres",
            user="postgres." + ref,
            password=password,
            sslmode="verify-full",
            sslrootcert=str(ROOT / "web/backend/prod-ca-2021.crt"),
            connect_timeout=12,
            prepare_threshold=None,
        ) as db:
            if db.execute(
                "SELECT to_regnamespace('ppadeon'),to_regrole('ppadeon_api')"
            ).fetchone() != (None, None):
                raise ValueError("existing database")
            progress("비공개 사진 버킷 생성")
            if bucket is None:
                storage.post(
                    "bucket",
                    json={
                        "id": BUCKET,
                        "name": BUCKET,
                        "public": False,
                        "file_size_limit": 12000000,
                        "allowed_mime_types": ["image/jpeg", "image/png"],
                    },
                ).raise_for_status()
            progress("업무 테이블 11개와 전용 역할 생성")
            db.execute(
                (ROOT / "supabase/migrations/20261224000100_ppadeon.sql").read_text(
                    "utf8"
                )
            )
            fresh = secrets.token_urlsafe(36)
            db.execute(
                sql.SQL("ALTER ROLE ppadeon_api PASSWORD {}").format(sql.Literal(fresh))
            )
            if (
                db.execute(
                    "SELECT count(*) FROM information_schema.tables WHERE table_schema='ppadeon'"
                ).fetchone()[0]
                != 11
            ):
                raise RuntimeError("schema")
            dsn = f"postgresql://ppadeon_api.{ref}:{quote(fresh, safe='')}@{host}:6543/postgres"
            for name, value in (
                ("ppadeon-storage-key", key),
                ("ppadeon-admin-password", admin),
                ("ppadeon-db-url", dsn),
            ):
                progress("Google Secret Manager 등록 · " + name)
                subprocess.run(
                    [
                        GCLOUD,
                        "secrets",
                        "versions",
                        "add",
                        name,
                        "--project=" + project,
                        "--data-file=-",
                        "--quiet",
                    ],
                    input=value.encode(),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                    timeout=60,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
    progress("설정 완료")


def setup_values(text):
    names = ("SUPABASE_SESSION_POOLER_URI", "SUPABASE_DB_PASSWORD",
             "SUPABASE_SECRET_KEY", "PPA_ADMIN_PASSWORD")
    values = {}
    for line in text.splitlines():
        name, sep, value = line.partition("=")
        name = name.strip()
        if not sep or name not in names:
            continue
        if name in values:
            raise ValueError("중복 항목 " + name)
        value = value.strip()
        if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        values[name] = value
    # Session pooler URIs may already contain the URL-encoded password.
    values.setdefault("SUPABASE_DB_PASSWORD", "")
    missing = [name for name in names if name != "SUPABASE_DB_PASSWORD" and not values.get(name)]
    if missing:
        raise ValueError("입력 필요 " + ", ".join(missing))
    if not values["SUPABASE_SECRET_KEY"].startswith("sb_secret_"):
        raise ValueError("SUPABASE_SECRET_KEY는 sb_secret_로 시작해야 합니다.")
    if len(values["PPA_ADMIN_PASSWORD"].strip()) < 12:
        raise ValueError("PPA_ADMIN_PASSWORD는 12자 이상이어야 합니다.")
    return [values[name] for name in names]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-env", action="store_true", help="Read setup values from the root .env")
    args = parser.parse_args()
    project = setting("FIREBASE_PROJECT_ID", r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
    ref = setting("SUPABASE_PROJECT_REF", r"[a-z0-9]{20}")
    if args.from_env:
        try:
            values = setup_values((ROOT / ".env").read_text("utf-8-sig"))
        except UnicodeError:
            raise SystemExit(".env 파일을 UTF-8로 저장하세요.") from None
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        try:
            _, password = parse_connection(values[0], ref, values[1])
        except ValueError:
            raise SystemExit("Session pooler URI, SUPABASE_DB_PASSWORD, SUPABASE_PROJECT_REF를 확인하세요.") from None
        if values[3] in (password, values[2]):
            raise SystemExit("빠던 관리자 전용 비밀번호를 따로 설정하세요.")
        try:
            configure(project, ref, values, print)
        except Exception as exc:
            raise SystemExit("설정 실패 · " + type(exc).__name__) from None
        return
    root = tk.Tk()
    root.title("빠던 | Supabase 최초 연결")
    root.attributes("-topmost", True)
    root.after(2500, lambda: root.attributes("-topmost", False))
    pane = ttk.Frame(root, padding=22)
    pane.pack(fill="both", expand=True)

    def label(text):
        ttk.Label(pane, text=text).pack(anchor="w", pady=(8, 3))

    label(f"Google Cloud   {project}     /     Supabase   {ref}")
    label("새 프로젝트 전용입니다. 기존 빠던 스키마나 역할이 있으면 중단합니다.")
    fields = []
    for title in [
        "Connect → Direct → Session pooler → URI  (비밀번호 자리 그대로 전체 복사)",
        "Supabase DB 암호  (URI에 실제 암호가 포함된 경우 생략)",
        "Connect → Server → SUPABASE_SECRET_KEY  (sb_secret_로 시작)",
        "새 빠던 관리자 암호  (12자 이상, 별도 보관)",
    ]:
        label(title)
        entry = ttk.Entry(pane, width=76, show="*")
        entry.pack(fill="x", ipady=5)
        fields.append(entry)
    label(
        "DB 관리자 접속 정보는 이 창에서만 사용합니다. 앱 전용 정보는 Google Secret Manager에 저장합니다."
    )
    status = tk.StringVar(value="입력 대기")
    ttk.Label(pane, textvariable=status).pack(pady=12)

    def progress(text):
        status.set(text)
        root.update_idletasks()

    def submit():
        button.config(state="disabled")
        try:
            configure(project, ref, [e.get() for e in fields], progress)
        except Exception as exc:
            progress("실패 · " + status.get() + " (" + type(exc).__name__ + ")")
            button.config(state="normal")
            return
        for field in fields:
            field.delete(0, tk.END)
        messagebox.showinfo(
            "빠던", "연결 설정을 완료했습니다. 이제 배포 검증을 진행할 수 있습니다."
        )
        root.destroy()

    button = ttk.Button(pane, text="DB와 비공개 버킷 생성 및 비밀 등록", command=submit)
    button.pack(fill="x", ipady=5)
    fields[0].focus_set()
    root.mainloop()


if __name__ == "__main__":
    main()
