"""EC2 entry point after provisioning. Offline by default. Never changes DNS."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRANSFER = ROOT / "deploy/aws_transfer.py"
COMPOSE = ["docker", "compose", "-f", str(ROOT / "deploy/aws/compose.yaml")]


def run(*args, env=None, cwd=ROOT):
    subprocess.run(args, check=True, env=env, cwd=cwd)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path, nargs="?")
    parser.add_argument("--sha256")
    parser.add_argument("--confirm")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--assets-only", action="store_true")
    args = parser.parse_args()
    transfer = [sys.executable, "-B", str(TRANSFER)]
    if args.assets_only:
        if args.archive:
            parser.error("No database archive for an assets-only release")
        transfer.append("--assets-only")
    elif args.archive and args.sha256:
        transfer.extend([str(args.archive.resolve()), "--sha256", args.sha256])
    else:
        parser.error("First import needs the backup ZIP and --sha256")
    run(*transfer)
    if not args.apply:
        return
    host = os.environ.get("PPA_HOST")
    if not (
        host
        and os.getenv("PPA_PUBLIC_URL") == "https://" + host
        and args.confirm
        and os.getenv("PPA_TARGET") == "aws"
    ):
        parser.error("Check PPA_HOST, PPA_PUBLIC_URL, PPA_TARGET and --confirm")
    # Do not pass the migration role or application secrets to npm or Docker builds.
    clean = {
        k: os.environ[k]
        for k in ("HOME", "PATH", "LANG", "DOCKER_CONFIG")
        if k in os.environ
    }
    runtime = {k: v for k, v in os.environ.items() if k != "PPA_MIGRATION_URL"}
    run(*COMPOSE, "config", "--quiet", env=runtime)
    run("npm", "ci", "--ignore-scripts", cwd=ROOT / "web", env=clean)
    run("npm", "run", "build", cwd=ROOT / "web", env=clean)
    run(
        "docker",
        "build",
        "--build-arg",
        "REQUIREMENTS=requirements-aws.txt",
        "-t",
        "ppadeon-api:" + os.environ["PPA_RELEASE"],
        "web",
        env=clean,
    )
    run(*transfer, "--apply", "--confirm", args.confirm)
    run(*COMPOSE, "up", "-d", "--no-build", "--force-recreate", "--wait", env=runtime)
    print(
        "Containers started. Test HTTPS, login and project access before routing users."
    )


if __name__ == "__main__":
    main()
