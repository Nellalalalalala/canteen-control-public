#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from create_windows_host_bundle import build_windows_host_bundle, read_version


ROOT_DIR = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT_DIR / "host-dist"
INSTALLER_DIR = ROOT_DIR / "host-control" / "windows-installer"
PAYLOAD_DIR = INSTALLER_DIR / "payload"
PAYLOAD_ARCHIVE = PAYLOAD_DIR / "canteen-control-host-windows.zip"


def sha256sum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_installer() -> Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    PAYLOAD_DIR.mkdir(parents=True, exist_ok=True)

    bundle_archive = build_windows_host_bundle()
    shutil.copy2(bundle_archive, PAYLOAD_ARCHIVE)

    version = read_version()
    output_path = DIST_DIR / f"canteen-control-host-migration-{version}.exe"

    env = os.environ.copy()
    env["CGO_ENABLED"] = "0"
    env["GOOS"] = "windows"
    env["GOARCH"] = "amd64"

    subprocess.run(
        ["go", "build", "-trimpath", "-o", str(output_path)],
        cwd=INSTALLER_DIR,
        env=env,
        check=True,
    )
    return output_path


def main() -> int:
    output_path = build_installer()
    print(output_path)
    print(sha256sum(output_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
