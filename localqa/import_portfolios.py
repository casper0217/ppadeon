"""Build local PostgreSQL QA portfolios from the private PNG export. Dry run by default."""

import argparse
import csv
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from argon2 import PasswordHasher
from database import HOME, MEDIA, ROOT, connect
from PIL import Image, ImageOps
from psycopg.types.json import Jsonb

sys.path.insert(0, str(ROOT / "web"))
from backend import demo_catalog as catalog

# Existing accounts retain their login, activity name, city and project history.
# Keep the original 40 login numbers stable when adding K01 through K06.
EXISTING = [
    "W03",
    "W02",
    "W05",
    "W06",
    "A01",
    "A05",
    "A02",
    "A07",
    "P01",
    "P02",
    "P03",
    "P04",
    "O01",
    "O03",
    "O05",
    "O04",
    "M01",
    "M02",
    "M03",
    "M04",
]
KIDS = [f"K{n:02}" for n in range(1, 7)]
BASE = EXISTING + sorted(set(catalog.PRODUCTS) - set(KIDS) - set(EXISTING))
PACKS = BASE + KIDS
VAULT = HOME / "accounts.clixml"
MAP = HOME / "portfolio-map.csv"


def email(n):
    return f"studio{n:02}@qa.ppadeon.example"


def credentials(first, last, directory):
    """Generate only missing QA identities. Keep secrets inside the host user's DPAPI vault."""
    script = r"""
    $ErrorActionPreference = 'Stop'
    $accounts = @(Import-Clixml -LiteralPath $env:QA_SEED_VAULT)
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $added = @{}
    $first = [int]$env:QA_FIRST
    $last = [int]$env:QA_LAST
    foreach ($number in $first..$last) {
        $login = 'studio{0:00}@qa.ppadeon.example' -f $number
        $matchesForLogin = @($accounts | Where-Object { $_.UserName -ceq $login })
        if ($matchesForLogin.Count -gt 1) { throw 'Duplicate QA account' }
        if (!$matchesForLogin.Count) {
            $bytes = New-Object byte[] 24
            $rng.GetBytes($bytes)
            $secret = ConvertTo-SecureString ([Convert]::ToBase64String($bytes)) -AsPlainText -Force
            $item = [System.Management.Automation.PSCredential]::new($login, $secret)
            $accounts += $item
        } else { $item = $matchesForLogin[0] }
        $added[$login] = $item.GetNetworkCredential().Password
    }
    $accounts | Export-Clixml -LiteralPath $env:QA_NEW_VAULT -NoClobber
    $saved = @(Import-Clixml -LiteralPath $env:QA_NEW_VAULT)
    $expected = $last + 10
    if ($saved.Count -ne $expected -or ($saved.UserName | Sort-Object -Unique).Count -ne $expected) {
        throw 'Check local QA vault'
    }
    foreach ($account in $saved) {
        if ($added.ContainsKey($account.UserName) -and
            $added[$account.UserName] -cne $account.GetNetworkCredential().Password) {
            throw 'QA vault mismatch'
        }
    }
    [Console]::Write(($added | ConvertTo-Json -Compress))
    """
    seed = VAULT if VAULT.exists() else ROOT.parent / "QA-members/accounts.clixml"
    # Let Windows PowerShell load its own Security module, even under pwsh 7.
    staged = directory / "accounts.clixml"
    env = dict(os.environ, QA_SEED_VAULT=str(seed), QA_NEW_VAULT=str(staged),
               QA_FIRST=str(first), QA_LAST=str(last))
    env.pop("PSMODULEPATH", None)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env=env,
        capture_output=True,
        check=False,
        timeout=45,
    )
    if result.returncode:
        raise RuntimeError("Could not verify QA vault for this Windows user")
    values = json.loads(result.stdout)
    if set(values) != {email(n) for n in range(first, last + 1)}:
        raise RuntimeError("Unexpected new accounts")
    # Persist before DB commit, so a retry can reuse the same credentials.
    staged.replace(VAULT)
    return values


def sources(folder, packs):
    files = {}
    indexes = [folder / "index.csv"] if packs == KIDS else folder.glob("*/index.csv")
    for index in indexes:
        with index.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                code = row["상품번호"]
                if (
                    code not in catalog.PRODUCTS
                    or row["상품명"] != catalog.PRODUCTS[code]
                ):
                    raise ValueError(f"Unknown product: {code}")
                role = next(
                    r for r, label in catalog.ROLES if label == row["사진 구분"]
                )
                rel = f"{code}/{code}_{role}.png"
                path = (index.parent / rel).resolve(strict=True)
                if (
                    row["파일명"] != rel
                    or not path.is_relative_to(folder.resolve())
                    or (code, role) in files
                ):
                    raise ValueError(f"Unexpected path or duplicate: {rel}")
                files[code, role] = path
    if (
        len(BASE) != 40 or len(set(PACKS)) != 46
        or set(files) != {(p, r) for p in packs for r, _ in catalog.ROLES}
        or len(list(folder.rglob("*.png"))) != len(packs) * 5
    ):
        raise ValueError(f"Expected {len(packs)} portfolios with five photos per studio")
    return files


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage(files, directory):
    pairs = {}
    for key, path in files.items():
        original = directory / (secrets.token_hex(18) + ".png")
        display = directory / (secrets.token_hex(18) + ".jpg")
        if not 0 < path.stat().st_size <= 24_000_000:
            raise ValueError(path.name)
        shutil.copyfile(path, original)
        with Image.open(original, formats=["PNG"]) as im:
            if im.width * im.height > 32_000_000 or im.is_animated:
                raise ValueError(path.name)
            image = ImageOps.exif_transpose(im).convert("RGBA")
            image.thumbnail((1440, 1440), Image.Resampling.LANCZOS)
            clean = Image.new("RGB", image.size, "white")
            clean.paste(image, mask=image.getchannel("A"))
            clean.save(display, quality=90, optimize=True)
        pairs[key] = [(p, digest(p)) for p in (original, display)]
    return pairs


def existing(db, lock=False):
    rows = db.execute(
        """
        SELECT id,email,name,profile,role,is_qa,active,review_status FROM ppadeon.users
        WHERE email = ANY(%s) ORDER BY email"""
        + (" FOR UPDATE" if lock else ""),
        ([email(n) for n in range(1, len(PACKS) + 1)],),
    ).fetchall()
    if len(rows) not in (20, len(BASE), len(PACKS)):
        raise ValueError("Expected 20, 40 or 46 QA studios")
    for n, (_, login, _, profile, role, qa, active, status) in enumerate(rows, 1):
        if (
            login != email(n)
            or role != "studio"
            or not qa
            or not active
            or status != "approved"
            or profile.get("portfolioCode") not in (None, PACKS[n - 1])
        ):
            raise ValueError(f"Check QA studio {n}")
    return rows


def save_photo(db, owner, path, checksum, visible, created):
    previous = db.execute(
        """
        SELECT id FROM ppadeon.photos WHERE owner=%s AND job=0 AND content_digest=%s
        AND right(id,4)=%s LIMIT 1""",
        (owner, checksum, path.suffix),
    ).fetchone()
    if previous:
        key = previous[0]
        if Path(key).name != key or digest(MEDIA / key) != checksum:
            raise ValueError("Stored photo mismatch")
        db.execute("UPDATE ppadeon.photos SET public=%s WHERE id=%s", (visible, key))
    else:
        key = path.name
        target = MEDIA / key
        with path.open("rb") as src, target.open("xb") as dst:
            created.append(target)
            shutil.copyfileobj(src, dst)
        db.execute(
            "INSERT INTO ppadeon.photos(id,owner,job,public,content_digest) "
            "VALUES(%s,%s,0,%s,%s)",
            (key, owner, visible, checksum),
        )
    return key


def apply(pairs, before, packs, report, directory):
    samples = {uid: (name, profile) for uid, name, profile in catalog.profiles()}
    templates = {item[-1]: samples[item[0]] for item in catalog.STUDIOS}
    created = []
    try:
        with connect() as db:
            db.execute("SET LOCAL lock_timeout='5s'")
            if existing(db, lock=True) != before:
                raise RuntimeError("QA profiles changed, run again")
            last = PACKS.index(packs[-1]) + 1
            if len(before) < last:
                secrets_by_email = credentials(len(before) + 1, last, directory)
                hasher = PasswordHasher()
                hashes = {login: hasher.hash(pw) for login, pw in secrets_by_email.items()}
            for pack in packs:
                n = PACKS.index(pack) + 1
                name, template = templates[pack]
                profile = dict(template, portfolioCode=pack)
                profile.pop("demo", None)
                # The private export has only the five original photos of each pack.
                profile["workImages"] = [f"{pack}_{n}" for n in range(1, 6)]
                profile["workCategories"] = profile["workCategories"][:5]
                if n <= len(before):
                    uid, _, name, current, *_ = before[n - 1]
                    profile["city"] = current.get("city") or profile["city"]
                else:
                    name = "[QA] " + name
                    uid = db.execute(
                        """INSERT INTO ppadeon.users(
                        email,name,role,salt,pw,is_qa,active,joined_at,review_status)
                        VALUES(%s,%s,'studio','',%s,1,1,%s,'approved') RETURNING id""",
                        (email(n), name, hashes[email(n)], time.time()),
                    ).fetchone()[0]
                db.execute(
                    "UPDATE ppadeon.photos SET public=0 WHERE owner=%s AND job=0 AND public=1",
                    (uid,),
                )
                urls = []
                for role, label in catalog.ROLES:
                    src, web = pairs[pack, role]
                    original = save_photo(db, uid, *src, 0, created)
                    image = save_photo(db, uid, *web, 1, created)
                    urls.append("/api/photo/" + image)
                    report.append([pack, uid, name, label, original, image, src[1]])
                if len(set(urls)) != 5:
                    raise ValueError(f"Duplicate photos in {pack}")
                profile.update(cover=urls[0], gallery=urls[1:])
                db.execute(
                    """UPDATE ppadeon.users SET profile=%s,review_version=review_version+1
                    WHERE id=%s AND profile IS DISTINCT FROM %s""",
                    (Jsonb(profile), uid, Jsonb(profile)),
                )
            if len(existing(db)) != last:
                raise RuntimeError("Check imported accounts")
            staged_map = directory / MAP.name
            with staged_map.open("x", newline="", encoding="utf-8-sig") as out:
                writer = csv.writer(out)
                writer.writerow(["코드", "회원번호", "스튜디오", "구분", "원본", "웹", "원본 SHA256"])
                writer.writerows(report)
    except BaseException:
        # Never delete an existing file. On a lost commit acknowledgement retain files for recovery.
        with connect() as db:
            for path in created:
                if not db.execute(
                    "SELECT 1 FROM ppadeon.photos WHERE id=%s", (path.name,)
                ).fetchone():
                    path.unlink(missing_ok=True)
        raise
    staged_map.replace(MAP)
    print(
        f"{last} QA studios. Processed {len(pairs)} photo pairs. New files: {len(created)}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--kids-only", action="store_true", help="Only update K01-K06 after the first 40 studios")
    args = parser.parse_args()
    folder = ROOT / "사진"
    packs = PACKS if (folder / "Studio_KIDS_30").is_dir() else BASE
    report = []
    with connect() as db:
        before = existing(db)
    if args.kids_only:
        if len(before) < len(BASE) or not VAULT.is_file():
            raise ValueError("Import the first 40 studios and verify the local vault first")
        packs = KIDS
        folder = folder / "Studio_KIDS_30"
        with MAP.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream)
            next(rows)
            report = [row for row in rows if row[0] not in KIDS]
        expected = {(p, str(row[0]), label) for p, row in zip(BASE, before)
                    for _, label in catalog.ROLES}
        if len(report) != len(expected) or {(r[0], r[1], r[3]) for r in report} != expected:
            raise ValueError("Existing QA portfolio map does not match the database")
    elif len(before) > len(packs):
        raise ValueError("Missing kids export for an existing 46-studio database")
    files = sources(folder, packs)
    print(f"Checked {len(files)} photos; existing studios: {len(before)}", flush=True)
    if args.apply:
        with TemporaryDirectory(dir=HOME) as folder:
            apply(stage(files, Path(folder)), before, packs, report, Path(folder))


if __name__ == "__main__":
    main()
