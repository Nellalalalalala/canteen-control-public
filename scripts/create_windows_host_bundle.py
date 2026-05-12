#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
HOST_CONTROL_DIR = ROOT_DIR / "host-control"
DIST_DIR = ROOT_DIR / "host-dist"
CACHE_DIR = ROOT_DIR / ".bundle-cache"
IGNORE_PATTERNS = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")
PYTHON_VERSION = "3.11.9"
PYTHON_SERIES = "311"
PYTHON_EMBED_ZIP = f"python-{PYTHON_VERSION}-embed-amd64.zip"
PYTHON_EMBED_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{PYTHON_EMBED_ZIP}"
TAILSCALE_PACKAGES_URL = "https://pkgs.tailscale.com/stable/"
TAILSCALE_INSTALLER_FALLBACK = "tailscale-setup-latest.exe"
WINDOWS_REQUIREMENTS = [
    "fastapi==0.135.3",
    "jinja2==3.1.6",
    "openpyxl==3.1.5",
    "python-multipart==0.0.26",
    "uvicorn==0.44.0",
]


def read_version() -> str:
    payload = json.loads((ROOT_DIR / "desktop-client" / "package.json").read_text(encoding="utf-8"))
    return str(payload.get("version", "0.0.0"))


def copy_item(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, target, dirs_exist_ok=True, ignore=IGNORE_PATTERNS)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def ensure_download(url: str, target_path: Path) -> Path:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        return target_path
    with urllib.request.urlopen(url) as response, target_path.open("wb") as handle:
        shutil.copyfileobj(response, handle)
    return target_path


def resolve_tailscale_installer() -> tuple[str, str]:
    try:
        html = urllib.request.urlopen(TAILSCALE_PACKAGES_URL).read().decode("utf-8", "ignore")
    except OSError:
        return (TAILSCALE_INSTALLER_FALLBACK, f"{TAILSCALE_PACKAGES_URL}{TAILSCALE_INSTALLER_FALLBACK}")

    match = re.search(r'href="(tailscale-setup-full-[^"]+\.exe)"', html)
    if match:
        installer_name = match.group(1)
        return (installer_name, f"{TAILSCALE_PACKAGES_URL}{installer_name}")

    return (TAILSCALE_INSTALLER_FALLBACK, f"{TAILSCALE_PACKAGES_URL}{TAILSCALE_INSTALLER_FALLBACK}")


def download_windows_wheels(wheelhouse: Path) -> None:
    wheelhouse.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "pip",
        "download",
        "--dest",
        str(wheelhouse),
        "--only-binary",
        ":all:",
        "--platform",
        "win_amd64",
        "--implementation",
        "cp",
        "--python-version",
        PYTHON_SERIES,
        "--abi",
        f"cp{PYTHON_SERIES}",
        *WINDOWS_REQUIREMENTS,
    ]
    subprocess.run(command, check=True)


def unpack_zip(source: Path, target_dir: Path) -> None:
    with zipfile.ZipFile(source) as archive:
        archive.extractall(target_dir)


def prepare_embedded_python(bundle_root: Path) -> None:
    embed_archive = ensure_download(PYTHON_EMBED_URL, CACHE_DIR / PYTHON_EMBED_ZIP)
    python_dir = bundle_root / "python"
    python_dir.mkdir(parents=True, exist_ok=True)
    unpack_zip(embed_archive, python_dir)

    pth_files = sorted(python_dir.glob("python*._pth"))
    if not pth_files:
        raise RuntimeError("Embedded Python _pth file was not found.")

    pth_path = pth_files[0]
    original_lines = [line.rstrip("\r\n") for line in pth_path.read_text(encoding="utf-8").splitlines()]
    cleaned_lines = [
        line
        for line in original_lines
        if line not in {"Lib", "Lib/site-packages", "import site", "#import site"}
    ]
    cleaned_lines.extend(["Lib", "Lib/site-packages", "import site"])
    pth_path.write_text("\n".join(cleaned_lines) + "\n", encoding="utf-8")

    wheelhouse = CACHE_DIR / f"wheelhouse-win{PYTHON_SERIES}"
    download_windows_wheels(wheelhouse)
    site_packages = python_dir / "Lib" / "site-packages"
    site_packages.mkdir(parents=True, exist_ok=True)

    for wheel_path in sorted(wheelhouse.glob("*.whl")):
        unpack_zip(wheel_path, site_packages)


def build_host_defaults() -> dict[str, str]:
    payload = {
        "host": os.getenv("CANTEEN_HOST_BIND", "0.0.0.0").strip() or "0.0.0.0",
        "port": os.getenv("CANTEEN_HOST_PORT", "8010").strip() or "8010",
        "public_url": os.getenv("CANTEEN_PUBLIC_URL", "").strip(),
        "access_key": os.getenv("CANTEEN_ACCESS_KEY", "").strip(),
    }
    return payload


def add_runtime_defaults(bundle_root: Path) -> None:
    defaults_path = bundle_root / "host-defaults.json"
    defaults_path.write_text(
        json.dumps(build_host_defaults(), ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )


def add_tailscale_installer(bundle_root: Path) -> None:
    installer_name, installer_url = resolve_tailscale_installer()
    cached_installer = ensure_download(installer_url, CACHE_DIR / installer_name)
    target = bundle_root / "installers" / "tailscale-setup-latest.exe"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached_installer, target)


def build_windows_host_bundle() -> Path:
    version = read_version()
    bundle_name = f"canteen-control-host-windows-{version}"
    bundle_root = DIST_DIR / bundle_name

    if bundle_root.exists():
        shutil.rmtree(bundle_root)
    bundle_root.mkdir(parents=True, exist_ok=True)

    copy_map = {
        ROOT_DIR / "src": bundle_root / "src",
        ROOT_DIR / "assets": bundle_root / "assets",
        ROOT_DIR / "data": bundle_root / "data",
        ROOT_DIR / "app_updates": bundle_root / "app_updates",
        ROOT_DIR / "requirements.txt": bundle_root / "requirements.txt",
        HOST_CONTROL_DIR / "start-host-windows.bat": bundle_root / "start-host-windows.bat",
        HOST_CONTROL_DIR / "windows_host_console.py": bundle_root / "windows_host_console.py",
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
    prepare_embedded_python(bundle_root)
    add_runtime_defaults(bundle_root)
    add_tailscale_installer(bundle_root)

    archive_base = DIST_DIR / bundle_name
    archive_path = Path(shutil.make_archive(str(archive_base), "zip", DIST_DIR, bundle_name))
    return archive_path


def main() -> int:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    archive_path = build_windows_host_bundle()
    print(archive_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
