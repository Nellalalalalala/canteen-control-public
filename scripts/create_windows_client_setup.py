#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
DESKTOP_DIR = ROOT_DIR / "desktop-client"
INSTALLER_DIR = DESKTOP_DIR / "windows-setup-installer"
PAYLOAD_DIR = INSTALLER_DIR / "payload"
PAYLOAD_ARCHIVE = PAYLOAD_DIR / "produktionsliste-win-unpacked.zip"
DIST_DIR = DESKTOP_DIR / "dist"


def read_version() -> str:
    import json

    payload = json.loads((DESKTOP_DIR / "package.json").read_text(encoding="utf-8"))
    return str(payload.get("version", "0.0.0"))


def sha256sum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_setup() -> Path:
    PAYLOAD_DIR.mkdir(parents=True, exist_ok=True)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    win_unpacked_dir = DIST_DIR / "win-unpacked"
    if not win_unpacked_dir.exists():
        raise FileNotFoundError(f"Missing Windows app directory: {win_unpacked_dir}")

    archive_base = DIST_DIR / "produktionsliste-win-unpacked"
    payload_source = Path(shutil.make_archive(str(archive_base), "zip", DIST_DIR, "win-unpacked"))
    shutil.copy2(payload_source, PAYLOAD_ARCHIVE)

    version = read_version()
    output_path = DIST_DIR / f"Produktionsliste-Setup-{version}.exe"

    env = os.environ.copy()
    env["CGO_ENABLED"] = "0"
    env["GOOS"] = "windows"
    env["GOARCH"] = "amd64"

    subprocess.run(
        [
            "go",
            "build",
            "-trimpath",
            "-ldflags",
            f"-X main.appVersion={version}",
            "-o",
            str(output_path),
        ],
        cwd=INSTALLER_DIR,
        env=env,
        check=True,
    )
    return output_path


def main() -> int:
    output_path = build_setup()
    print(output_path)
    print(sha256sum(output_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
