"""Build the two launchers beside the editor without packaging any local assets."""
from pathlib import Path
import subprocess
import os

root = Path(__file__).resolve().parents[1]
compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
for suffix, flags in [("", []), ("-Photoshop", ["/define:PHOTOSHOP"])]:
    subprocess.run([str(compiler), "/nologo", "/codepage:65001", "/target:winexe",
                    r"/win32icon:app\mark.ico", *flags,
                    f"/out:OtgyeolCapture{suffix}.exe", str(root / "agent/Capture.cs")],
                   cwd=root / "otgyeol", check=True)
