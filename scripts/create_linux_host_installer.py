#!/usr/bin/env python3

from __future__ import annotations

import hashlib
from pathlib import Path

from create_linux_host_bundle import build_linux_host_bundle, read_version


ROOT_DIR = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT_DIR / "host-dist"

INSTALLER_MATRIX = {
    "generic": {
        "label": "Generic Linux",
        "install_block": """
echo "Generic installer: dependency installation is skipped."
echo "If tkinter or venv support is missing, install Python 3, python3-venv and tkinter manually."
""".strip(),
    },
    "ubuntu-debian": {
        "label": "Ubuntu / Debian",
        "install_block": """
if [ "${CANTEEN_SKIP_DEPS:-0}" = "1" ]; then
  echo "Skipping apt dependencies because CANTEEN_SKIP_DEPS=1"
else
  if ! command -v apt-get >/dev/null 2>&1; then
    echo "This installer expects apt-get. Use the generic installer or another Linux package."
    exit 1
  fi
  if command -v sudo >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv python3-tk
  elif [ "$(id -u)" -eq 0 ]; then
    apt-get update
    apt-get install -y python3 python3-venv python3-tk
  else
    echo "sudo is required to install dependencies automatically."
    exit 1
  fi
fi
""".strip(),
    },
    "fedora-rhel": {
        "label": "Fedora / RHEL",
        "install_block": """
if [ "${CANTEEN_SKIP_DEPS:-0}" = "1" ]; then
  echo "Skipping dnf/yum dependencies because CANTEEN_SKIP_DEPS=1"
else
  if command -v dnf >/dev/null 2>&1; then
    if command -v sudo >/dev/null 2>&1; then
      sudo dnf install -y python3 python3-tkinter
    elif [ "$(id -u)" -eq 0 ]; then
      dnf install -y python3 python3-tkinter
    else
      echo "sudo is required to install dependencies automatically."
      exit 1
    fi
  elif command -v yum >/dev/null 2>&1; then
    if command -v sudo >/dev/null 2>&1; then
      sudo yum install -y python3 tkinter
    elif [ "$(id -u)" -eq 0 ]; then
      yum install -y python3 tkinter
    else
      echo "sudo is required to install dependencies automatically."
      exit 1
    fi
  else
    echo "This installer expects dnf or yum. Use the generic installer or another Linux package."
    exit 1
  fi
fi
""".strip(),
    },
    "arch": {
        "label": "Arch Linux",
        "install_block": """
if [ "${CANTEEN_SKIP_DEPS:-0}" = "1" ]; then
  echo "Skipping pacman dependencies because CANTEEN_SKIP_DEPS=1"
else
  if ! command -v pacman >/dev/null 2>&1; then
    echo "This installer expects pacman. Use the generic installer or another Linux package."
    exit 1
  fi
  if command -v sudo >/dev/null 2>&1; then
    sudo pacman -Sy --noconfirm python tk
  elif [ "$(id -u)" -eq 0 ]; then
    pacman -Sy --noconfirm python tk
  else
    echo "sudo is required to install dependencies automatically."
    exit 1
  fi
fi
""".strip(),
    },
}

INSTALLER_TEMPLATE = """#!/usr/bin/env bash
set -euo pipefail

APP_LABEL="{app_label}"
INSTALLER_KIND="{installer_kind}"
DEFAULT_TARGET_DIR="${{CANTEEN_HOST_TARGET_DIR:-$HOME/.local/share/CanteenControlHost}}"

print_help() {{
  cat <<'EOF'
$APP_LABEL

This installer extracts the current Canteen Control host snapshot into:
  $DEFAULT_TARGET_DIR

Optional environment variables:
  CANTEEN_HOST_TARGET_DIR  Override the installation directory
  CANTEEN_SKIP_DEPS=1      Skip automatic package installation
EOF
}}

if [ "${{1:-}}" = "--help" ] || [ "${{1:-}}" = "-h" ]; then
  print_help
  exit 0
fi

TARGET_DIR="$DEFAULT_TARGET_DIR"
mkdir -p "$TARGET_DIR"

{install_block}

ARCHIVE_LINE="$(awk '/^__ARCHIVE_BELOW__$/ {{ print NR + 1; exit 0; }}' "$0")"
if [ -z "$ARCHIVE_LINE" ]; then
  echo "Could not locate the embedded archive."
  exit 1
fi

tail -n +"$ARCHIVE_LINE" "$0" | tar -xzf - -C "$TARGET_DIR"

HOST_ROOT="$TARGET_DIR/canteen-control-host-linux"
if [ ! -d "$HOST_ROOT" ]; then
  echo "Extracted host directory was not found: $HOST_ROOT"
  exit 1
fi

chmod +x "$HOST_ROOT/start-host-linux.sh"
mkdir -p "$HOME/.local/bin"
ln -sfn "$HOST_ROOT/start-host-linux.sh" "$HOME/.local/bin/canteen-control-host"

cat <<EOF

$APP_LABEL was installed.
Host root : $HOST_ROOT
Launcher  : $HOST_ROOT/start-host-linux.sh
Shortcut  : $HOME/.local/bin/canteen-control-host

Next step:
  "$HOST_ROOT/start-host-linux.sh"
EOF
exit 0
__ARCHIVE_BELOW__
"""


def sha256sum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_linux_installers(archive_path: Path | None = None) -> list[Path]:
    resolved_archive_path = archive_path or build_linux_host_bundle()
    version = read_version()
    payload = resolved_archive_path.read_bytes()
    outputs: list[Path] = []

    for kind, config in INSTALLER_MATRIX.items():
        output_path = DIST_DIR / f"canteen-control-host-linux-{kind}-{version}.run"
        script = INSTALLER_TEMPLATE.format(
            app_label=f"Canteen Control Host Installer ({config['label']})",
            installer_kind=kind,
            install_block=config["install_block"],
        )
        with output_path.open("wb") as handle:
            handle.write(script.encode("utf-8"))
            handle.write(payload)
        output_path.chmod(0o755)
        outputs.append(output_path)

    return outputs


def main() -> int:
    outputs = build_linux_installers()
    for path in outputs:
        print(path)
        print(sha256sum(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
