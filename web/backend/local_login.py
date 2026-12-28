"""Optional QA credentials for the host Windows user only."""

import os
import subprocess
from pathlib import Path


def windows_password(email):
    path = os.environ.get("PPA_LOCAL_QA_FILE", "")
    if os.name != "nt" or not path or not Path(path).is_file():
        return None
    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                (
                    "$ErrorActionPreference='Stop'; "
                    "$accounts=Import-Clixml -LiteralPath $env:PPA_LOCAL_QA_FILE; "
                    "$account=$accounts | Where-Object { $_.UserName -ceq $env:LOCAL_QA_EMAIL }; "
                    "if ($account) {[Console]::Write($account.GetNetworkCredential().Password)}"
                ),
            ],
            env=dict(os.environ, LOCAL_QA_EMAIL=email),
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=12,
            check=True,
        )
        return result.stdout.decode("ascii")
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None
