#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = "8010"
DEFAULT_PUBLIC_URL = ""
CONFIG_FILENAME = "windows-host-config.json"
DEFAULTS_FILENAME = "host-defaults.json"
TAILSCALE_INSTALLER_RELATIVE = Path("installers") / "tailscale-setup-latest.exe"
TAILSCALE_COMMON_PATHS = (
    Path("C:/Program Files/Tailscale/tailscale.exe"),
    Path("C:/Program Files (x86)/Tailscale/tailscale.exe"),
)
FUNNEL_URL_PATTERN = re.compile(r"https://[^\s|]+")


def detect_project_root(script_dir: Path) -> Path:
    candidates = [script_dir, script_dir.parent]
    for candidate in candidates:
        if (candidate / "src" / "canteen_control" / "main.py").exists():
            return candidate
    return script_dir


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = detect_project_root(SCRIPT_DIR)
HOST_RUNTIME_DIR = PROJECT_ROOT / ".host-runtime"
CONFIG_PATH = HOST_RUNTIME_DIR / CONFIG_FILENAME
DEFAULTS_PATH = PROJECT_ROOT / DEFAULTS_FILENAME
TAILSCALE_INSTALLER_PATH = PROJECT_ROOT / TAILSCALE_INSTALLER_RELATIVE


def bundled_python() -> Path | None:
    candidates = [
        PROJECT_ROOT / "python" / "python.exe",
        PROJECT_ROOT / "python" / "pythonw.exe",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def read_json(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")


def normalize_public_url(value: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        return ""
    candidate = trimmed if "://" in trimmed else f"https://{trimmed}"
    parsed = urllib.parse.urlsplit(candidate)
    if not parsed.scheme or not parsed.netloc:
        return ""
    path = parsed.path.rstrip("/")
    normalized_path = f"{path}/" if path else "/"
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, normalized_path, "", ""))


def build_invite_url(public_url: str, access_key: str) -> str:
    normalized = normalize_public_url(public_url)
    if not normalized:
        return ""
    parsed = urllib.parse.urlsplit(normalized)
    query = urllib.parse.urlencode({"access_key": access_key}) if access_key else ""
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))


def local_url_for_port(port: str) -> str:
    return f"http://127.0.0.1:{port.strip() or DEFAULT_PORT}/"


def prompt_value(label: str, default: str) -> str:
    value = input(f"{label} [{default}]: ").strip()
    return value or default


def prompt_yes_no(label: str, default: bool) -> bool:
    suffix = "Y/n" if default else "y/N"
    value = input(f"{label} [{suffix}]: ").strip().lower()
    if not value:
        return default
    return value in {"y", "yes", "1", "true"}


def load_defaults() -> dict[str, str]:
    payload = {
        "host": DEFAULT_HOST,
        "port": DEFAULT_PORT,
        "public_url": DEFAULT_PUBLIC_URL,
        "access_key": "",
    }
    raw = read_json(DEFAULTS_PATH)
    for key in payload:
        value = raw.get(key)
        if isinstance(value, str):
            payload[key] = value.strip()
    return payload


def load_previous_snapshot_config() -> dict[str, object]:
    parent_dir = PROJECT_ROOT.parent
    if not parent_dir.exists():
        return {}

    latest_path: Path | None = None
    latest_mtime = 0.0
    try:
        siblings = list(parent_dir.iterdir())
    except OSError:
        return {}

    for sibling in siblings:
        if sibling == PROJECT_ROOT or not sibling.is_dir():
            continue
        candidate = sibling / HOST_RUNTIME_DIR.name / CONFIG_FILENAME
        if not candidate.exists():
            continue
        try:
            mtime = candidate.stat().st_mtime
        except OSError:
            mtime = 0.0
        if latest_path is None or mtime >= latest_mtime:
            latest_path = candidate
            latest_mtime = mtime

    if latest_path is None:
        return {}
    return read_json(latest_path)


def load_or_edit_config() -> dict[str, str]:
    defaults = load_defaults()
    existing = read_json(CONFIG_PATH)
    inherited_existing = False
    if not existing:
        existing = load_previous_snapshot_config()
        inherited_existing = bool(existing)
    host = str(existing.get("host", defaults["host"]))
    port = str(existing.get("port", defaults["port"]))
    public_url = str(existing.get("public_url", defaults["public_url"]))
    access_key = str(existing.get("access_key", defaults["access_key"]))

    if existing:
        if inherited_existing:
            print("Imported saved configuration from the previous host snapshot.")
        print("Saved configuration found.")
        print(f"  host: {host}")
        print(f"  port: {port}")
        print(f"  public URL: {public_url or '-'}")
        print(f"  access key: {'set' if access_key else 'empty'}")
        if prompt_yes_no("Edit these settings now?", False):
            host = prompt_value("Bind host", host)
            port = prompt_value("Port", port)
            public_url = prompt_value("Public URL", public_url)
            access_key = input("Access key [press Enter to keep current]: ").strip() or access_key
    else:
        print("No saved configuration found. Bundled migration defaults:")
        print(f"  host: {host}")
        print(f"  port: {port}")
        print(f"  public URL: {public_url or '-'}")
        print(f"  access key: {'set' if access_key else 'empty'}")
        if prompt_yes_no("Change these settings before first start?", False):
            host = prompt_value("Bind host", host or DEFAULT_HOST)
            port = prompt_value("Port", port or DEFAULT_PORT)
            public_url = prompt_value("Public URL", public_url)
            prompt_label = "Access key [press Enter to use bundled default or generate]"
            access_key = input(f"{prompt_label}: ").strip() or access_key

    if not access_key:
        access_key = secrets.token_urlsafe(24)
        print(f"Generated access key: {access_key}")

    payload = {
        "host": host or DEFAULT_HOST,
        "port": port or DEFAULT_PORT,
        "public_url": normalize_public_url(public_url),
        "access_key": access_key,
    }
    write_json(CONFIG_PATH, payload)
    return payload


def locate_tailscale() -> Path | None:
    discovered = shutil.which("tailscale")
    if discovered:
        return Path(discovered)
    for candidate in TAILSCALE_COMMON_PATHS:
        if candidate.exists():
            return candidate
    return None


def run_command(
    command: list[str],
    *,
    capture_output: bool = True,
    check: bool = False,
    timeout: int | None = None,
) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            command,
            check=check,
            text=True,
            capture_output=capture_output,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def ensure_tailscale_installed() -> Path | None:
    installed = locate_tailscale()
    if installed:
        print(f"Tailscale detected: {installed}")
        return installed

    if not TAILSCALE_INSTALLER_PATH.exists():
        print("Tailscale is not installed and the bundled installer was not found.")
        return None

    print("Tailscale is not installed on this computer.")
    if not prompt_yes_no("Run the bundled Tailscale installer now?", True):
        return None

    print("Starting the official Tailscale installer. Confirm the Windows UAC prompt if asked.")
    try:
        subprocess.run([str(TAILSCALE_INSTALLER_PATH)], check=False)
    except OSError:
        print("Could not start the bundled Tailscale installer.")
        return None

    for _ in range(12):
        installed = locate_tailscale()
        if installed:
            print(f"Tailscale installed: {installed}")
            return installed
        time.sleep(1)

    print("Tailscale installer finished, but tailscale.exe was not detected yet.")
    return None


def tailscale_status(tailscale_path: Path) -> dict[str, object] | None:
    result = run_command([str(tailscale_path), "status", "--json"], capture_output=True, timeout=15)
    if result is None or result.returncode != 0 or not result.stdout:
        return None
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def tailscale_logged_in(status: dict[str, object] | None) -> bool:
    if not status:
        return False
    return status.get("BackendState") == "Running"


def prompt_tailscale_login(tailscale_path: Path) -> bool:
    print()
    print("Tailscale is installed but not logged in.")
    print("A browser window may open so you can authenticate the office PC in your tailnet.")
    if not prompt_yes_no("Run 'tailscale up' now?", True):
        return False

    try:
        subprocess.run([str(tailscale_path), "up"], check=False)
    except OSError:
        print("Could not start 'tailscale up'.")
        return False

    return tailscale_logged_in(tailscale_status(tailscale_path))


def extract_public_url_from_text(text: str) -> str:
    match = FUNNEL_URL_PATTERN.search(text or "")
    if not match:
        return ""
    return normalize_public_url(match.group(0))


def detect_funnel_url(tailscale_path: Path) -> str:
    result = run_command([str(tailscale_path), "funnel", "status"], capture_output=True, timeout=15)
    if result is None:
        return ""
    combined = "\n".join(part for part in [result.stdout, result.stderr] if part)
    return extract_public_url_from_text(combined)


def enable_tailscale_funnel(tailscale_path: Path, local_url: str) -> str:
    print()
    print("Trying to enable Tailscale Funnel for the local server...")
    result = run_command(
        [str(tailscale_path), "funnel", "--bg", local_url],
        capture_output=True,
        timeout=120,
    )
    combined = "\n".join(
        part for part in [result.stdout if result else "", result.stderr if result else ""] if part
    )
    public_url = extract_public_url_from_text(combined)
    if public_url:
        return public_url
    return detect_funnel_url(tailscale_path)


def wait_for_health(port: str, process: subprocess.Popen[str], timeout_seconds: int = 25) -> bool:
    deadline = time.time() + timeout_seconds
    url = f"http://127.0.0.1:{port}/health"
    while time.time() < deadline:
        if process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.5)
    return False


def print_connection_summary(config: dict[str, str]) -> None:
    local_url = local_url_for_port(config["port"])
    invite_target = config["public_url"] or local_url
    invite_url = build_invite_url(invite_target, config["access_key"])
    print()
    print("Canteen Control host is ready.")
    print(f"Local URL : {local_url}")
    print(f"Public URL: {config['public_url'] or '-'}")
    print(f"Invite URL: {invite_url}")
    print("Press Ctrl+C to stop the server.")
    print()


def main() -> int:
    python_path = bundled_python()
    if python_path is None:
        print("Bundled Python runtime was not found.")
        return 1

    print("Canteen Control Windows Host Migration")
    print("This package contains the current database, Excel template, app updates and host runtime.")
    print()

    config = load_or_edit_config()
    tailscale_path = ensure_tailscale_installed()

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["CANTEEN_ACCESS_KEY"] = config["access_key"]

    command = [
        str(python_path),
        "-m",
        "uvicorn",
        "src.canteen_control.main:app",
        "--host",
        config["host"],
        "--port",
        config["port"],
    ]

    print()
    print("Starting Canteen Control server...")
    process = subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    try:
        if wait_for_health(config["port"], process):
            print("Health check: OK")
        else:
            print("Health check: pending or failed")

        if tailscale_path is not None:
            status = tailscale_status(tailscale_path)
            if not tailscale_logged_in(status):
                if prompt_tailscale_login(tailscale_path):
                    status = tailscale_status(tailscale_path)

            if tailscale_logged_in(status):
                detected_public_url = detect_funnel_url(tailscale_path)
                if not detected_public_url and prompt_yes_no("Enable Tailscale Funnel for this server now?", True):
                    detected_public_url = enable_tailscale_funnel(
                        tailscale_path,
                        local_url_for_port(config["port"]),
                    )

                if detected_public_url:
                    config["public_url"] = detected_public_url
                    write_json(CONFIG_PATH, config)
                    print(f"Detected Funnel URL: {detected_public_url}")
                elif not config["public_url"]:
                    print("No public Funnel URL detected yet. You can add it later in the saved config.")

        print_connection_summary(config)

        assert process.stdout is not None
        for line in process.stdout:
            print(line.rstrip())
    except KeyboardInterrupt:
        print()
        print("Stopping server...")
        process.terminate()
    finally:
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    print(f"Server stopped with exit code {process.returncode}.")
    input("Press Enter to close this window...")
    return int(process.returncode or 0)


if __name__ == "__main__":
    raise SystemExit(main())
