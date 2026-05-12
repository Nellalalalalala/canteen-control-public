#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
APP_UPDATES_DIR = ROOT_DIR / "app_updates"
DOWNLOADS_DIR = APP_UPDATES_DIR / "downloads"
MANIFEST_PATH = APP_UPDATES_DIR / "manifest.json"
DEFAULT_FILENAMES = {
    "windows": "Produktionsliste-windows-{version}.exe",
    "android": "Produktionsliste-android-{version}.apk",
}
DEFAULT_MIME_TYPES = {
    "windows": "application/octet-stream",
    "android": "application/vnd.android.package-archive",
}
DEFAULT_DESCRIPTIONS = {
    "windows": "Windows-Aktualisierung fuer die Produktionsliste",
    "android": "Android-Aktualisierung fuer die Produktionsliste",
}


def sha256sum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest() -> dict[str, object]:
    if not MANIFEST_PATH.exists():
        return {"generated_at": None, "releases": {}}

    try:
        payload = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"generated_at": None, "releases": {}}

    if not isinstance(payload, dict):
        return {"generated_at": None, "releases": {}}

    releases = payload.get("releases")
    if not isinstance(releases, dict):
        releases = {}

    return {
        "generated_at": payload.get("generated_at"),
        "releases": releases,
    }


def write_manifest(manifest: dict[str, object]) -> None:
    APP_UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )


def publish_release(platform: str, artifact: Path, version: str, notes: str, channel: str) -> Path:
    if platform not in DEFAULT_FILENAMES:
        raise ValueError(f"Unsupported platform: {platform}")
    if not artifact.is_file():
        raise FileNotFoundError(f"Artifact not found: {artifact}")

    target_dir = DOWNLOADS_DIR / platform
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = DEFAULT_FILENAMES[platform].format(version=version)
    target_path = target_dir / filename
    shutil.copy2(artifact, target_path)

    manifest = load_manifest()
    releases = manifest.setdefault("releases", {})
    published_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    releases[platform] = {
        "version": version,
        "filename": filename,
        "url": f"/downloads/{platform}/{filename}",
        "sha256": sha256sum(target_path),
        "published_at": published_at,
        "notes": notes,
        "mime_type": DEFAULT_MIME_TYPES[platform],
        "description": DEFAULT_DESCRIPTIONS[platform],
        "channel": channel,
    }
    manifest["generated_at"] = published_at
    write_manifest(manifest)
    return target_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Publish desktop/mobile app updates for canteen-control.")
    parser.add_argument("--platform", choices=sorted(DEFAULT_FILENAMES), required=True)
    parser.add_argument("--artifact", required=True, help="Path to the built installer/apk.")
    parser.add_argument("--version", required=True, help="Semantic version to publish.")
    parser.add_argument("--notes", default="", help="Short release note shown in the shell.")
    parser.add_argument("--channel", default="stable", help="Release channel name.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    published_path = publish_release(
        platform=args.platform,
        artifact=Path(args.artifact).expanduser().resolve(),
        version=args.version.strip(),
        notes=args.notes.strip(),
        channel=args.channel.strip() or "stable",
    )
    print(published_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
