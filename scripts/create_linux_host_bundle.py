#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import shutil
import tarfile
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
HOST_CONTROL_DIR = ROOT_DIR / "host-control"
DIST_DIR = ROOT_DIR / "host-dist"
STAGING_DIR = DIST_DIR / ".linux-host-staging"
STABLE_BUNDLE_DIRNAME = "canteen-control-host-linux"
IGNORE_PATTERNS = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


def read_version() -> str:
    payload = json.loads((ROOT_DIR / "desktop-client" / "package.json").read_text(encoding="utf-8"))
    return str(payload.get("version", "0.0.0"))


def copy_item(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, target, dirs_exist_ok=True, ignore=IGNORE_PATTERNS)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def build_host_defaults() -> dict[str, str]:
    return {
        "host": os.getenv("CANTEEN_HOST_BIND", "0.0.0.0").strip() or "0.0.0.0",
        "port": os.getenv("CANTEEN_HOST_PORT", "8010").strip() or "8010",
        "public_url": os.getenv("CANTEEN_PUBLIC_URL", "").strip(),
        "access_key": os.getenv("CANTEEN_ACCESS_KEY", "").strip(),
    }


def add_runtime_defaults(bundle_root: Path) -> None:
    defaults_path = bundle_root / "host-defaults.json"
    defaults_path.write_text(
        json.dumps(build_host_defaults(), ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )


def build_linux_host_bundle() -> Path:
    version = read_version()
    archive_path = DIST_DIR / f"canteen-control-host-linux-{version}.tar.gz"

    if STAGING_DIR.exists():
        shutil.rmtree(STAGING_DIR)
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    bundle_root = STAGING_DIR / STABLE_BUNDLE_DIRNAME
    bundle_root.mkdir(parents=True, exist_ok=True)

    copy_map = {
        ROOT_DIR / "src": bundle_root / "src",
        ROOT_DIR / "assets": bundle_root / "assets",
        ROOT_DIR / "data": bundle_root / "data",
        ROOT_DIR / "app_updates": bundle_root / "app_updates",
        ROOT_DIR / "requirements.txt": bundle_root / "requirements.txt",
        HOST_CONTROL_DIR / "host_control.py": bundle_root / "host_control.py",
        HOST_CONTROL_DIR / "start-host-linux.sh": bundle_root / "start-host-linux.sh",
        HOST_CONTROL_DIR / "README-hosting.md": bundle_root / "README-hosting.md",
    }

    for source, target in copy_map.items():
        if source.exists():
            copy_item(source, target)

    host_downloads_dir = bundle_root / "app_updates" / "downloads" / "host"
    if host_downloads_dir.exists():
        shutil.rmtree(host_downloads_dir)

    (bundle_root / ".host-runtime").mkdir(exist_ok=True)
    (bundle_root / "data").mkdir(exist_ok=True)
    (bundle_root / "start-host-linux.sh").chmod(0o755)
    add_runtime_defaults(bundle_root)

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(bundle_root, arcname=STABLE_BUNDLE_DIRNAME)

    shutil.rmtree(STAGING_DIR)
    return archive_path


def main() -> int:
    archive_path = build_linux_host_bundle()
    print(archive_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
