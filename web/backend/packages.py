"""Deterministic, explicit installer allowlist shared by local and AWS publishing."""

import io
import zipfile


def build_tool(root, tool):
    editor = root / "otgyeol"
    files = root / "studio-tools"
    if tool == "delivery":
        sources = [(files / name, name) for name in ("Install.cmd", "Delivery.html")]
    elif tool == "otgyeol":
        sources = [
            (files / name, name) for name in ("Install-Editor.cmd", "Start-Editor.cmd")
        ]
        sources += [
            (editor / name, name)
            for name in (
                "requirements-win312-tested.txt",
                "install_assets.py",
                "assets.json",
                "Otgyeol-Photoshop.jsx",
                "4.0 안내.txt",
            )
        ]
        sources += [
            (editor / "app" / name, "app/" + name)
            for name in (
                "balance.py",
                "cut.py",
                "detail.py",
                "engine.py",
                "local_ai.py",
                "pearls.py",
                "precision.py",
                "start.py",
                "studio.py",
                "editor.js",
                "index.html",
                "mark.ico",
                "style.css",
                "work-order.html",
                "work-order.js",
                "AI-sources.txt",
                "BiRefNet-LICENSE.txt",
                "SAM2-LICENSE.txt",
            )
        ]
    else:
        raise ValueError("Unknown install package")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for source, name in sources:
            if (
                not source.is_file()
                or source.is_symlink()
                or not source.resolve().is_relative_to(root.resolve())
            ):
                raise FileNotFoundError("Missing installer source")
            if name.endswith(".cmd"):
                data = (
                    source.read_text(encoding="utf-8").replace("\n", "\r\n") + "\r\n"
                ).encode()
            else:
                data = source.read_bytes()
            archive.writestr(
                zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED
            )
    return buf.getvalue()
