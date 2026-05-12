#!/usr/bin/env python3

from __future__ import annotations

import hashlib
from pathlib import Path

from create_linux_host_bundle import build_linux_host_bundle
from create_linux_host_installer import build_linux_installers
from create_windows_host_bundle import read_version as read_windows_version
from create_windows_migration_installer import build_installer as build_windows_migration_installer


ROOT_DIR = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT_DIR / "host-dist"


def sha256sum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    linux_bundle = build_linux_host_bundle()
    linux_installers = build_linux_installers(linux_bundle)
    outputs = [
        linux_bundle,
        *linux_installers,
        build_windows_migration_installer(),
    ]
    windows_bundle = DIST_DIR / f"canteen-control-host-windows-{read_windows_version()}.zip"
    if windows_bundle.exists():
        outputs.insert(-1, windows_bundle)

    checksums_path = DIST_DIR / "host-release-checksums.txt"
    lines = [f"{sha256sum(path)}  {path.name}" for path in outputs]
    checksums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    outputs.append(checksums_path)

    for path in outputs:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
