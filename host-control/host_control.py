#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import json
import os
import queue
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import Tk, StringVar, ttk, messagebox
from tkinter.scrolledtext import ScrolledText


APP_TITLE = "Canteen Control Host"
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = "8010"
DEFAULT_PUBLIC_URL = ""
CONFIG_FILENAME = "host-config.json"
DEFAULTS_FILENAME = "host-defaults.json"
RUNTIME_STATE_FILENAME = "runtime-state.json"
HEALTH_TIMEOUT_SECONDS = 25
LOG_POLL_INTERVAL_MS = 200
STATUS_POLL_INTERVAL_MS = 1200


def detect_project_root(script_dir: Path) -> Path:
    candidates = [script_dir, script_dir.parent]
    for candidate in candidates:
        if (candidate / "src" / "canteen_control" / "main.py").exists():
            return candidate
    return script_dir


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = detect_project_root(SCRIPT_DIR)
HOST_RUNTIME_DIR = PROJECT_ROOT / ".host-runtime"
VENV_DIR = HOST_RUNTIME_DIR / "venv"
CONFIG_PATH = HOST_RUNTIME_DIR / CONFIG_FILENAME
DEFAULTS_PATH = PROJECT_ROOT / DEFAULTS_FILENAME
RUNTIME_STATE_PATH = HOST_RUNTIME_DIR / RUNTIME_STATE_FILENAME
REQUIREMENTS_PATH = PROJECT_ROOT / "requirements.txt"


def runtime_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def bundled_python() -> Path | None:
    candidates = [
        PROJECT_ROOT / "python" / "python.exe",
        PROJECT_ROOT / "python" / "pythonw.exe",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def load_defaults() -> dict[str, object]:
    payload: dict[str, object] = {
        "host": DEFAULT_HOST,
        "port": DEFAULT_PORT,
        "access_key": "",
        "public_url": DEFAULT_PUBLIC_URL,
    }
    raw = read_json(DEFAULTS_PATH)
    for key in payload:
        value = raw.get(key)
        if isinstance(value, str):
            payload[key] = value.strip()
    return payload


class HostControlApp:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("920x720")
        self.root.minsize(860, 620)

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.server_process: subprocess.Popen[str] | None = None
        self.is_starting = False
        self.last_exit_code: int | None = None

        config = self.load_config()
        self.host_var = StringVar(value=str(config.get("host", DEFAULT_HOST)))
        self.port_var = StringVar(value=str(config.get("port", DEFAULT_PORT)))
        self.access_key_var = StringVar(value=str(config.get("access_key", "")))
        self.public_url_var = StringVar(value=str(config.get("public_url", DEFAULT_PUBLIC_URL)))
        self.status_var = StringVar(value="Stopped")
        self.local_url_var = StringVar(value=local_url_for_port(self.port_var.get()))
        self.invite_url_var = StringVar(value="")

        self.build_ui()
        self.bind_events()
        self.refresh_urls()

        self.root.after(LOG_POLL_INTERVAL_MS, self.flush_logs)
        self.root.after(STATUS_POLL_INTERVAL_MS, self.poll_process_state)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.log(
            f"Project root: {PROJECT_ROOT}",
        )
        self.log(
            "Set the public URL only after Funnel or Cloudflare is configured on the office PC.",
        )

    def load_config(self) -> dict[str, object]:
        payload = load_defaults()
        existing = read_json(CONFIG_PATH)
        for key in payload:
            value = existing.get(key)
            if isinstance(value, str):
                payload[key] = value.strip()
        return payload

    def save_config(self) -> None:
        payload = {
            "host": self.host_var.get().strip() or DEFAULT_HOST,
            "port": self.port_var.get().strip() or DEFAULT_PORT,
            "access_key": self.access_key_var.get().strip(),
            "public_url": normalize_public_url(self.public_url_var.get().strip()),
        }
        write_json(CONFIG_PATH, payload)

    def build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=16)
        container.pack(fill="both", expand=True)

        header = ttk.Frame(container)
        header.pack(fill="x")
        ttk.Label(header, text=APP_TITLE, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(
            header,
            text="Portable host launcher for the FastAPI server. First start creates its own venv.",
        ).pack(anchor="w", pady=(4, 0))

        form = ttk.LabelFrame(container, text="Server Settings", padding=16)
        form.pack(fill="x", pady=(16, 12))
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        ttk.Label(form, text="Bind host").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 10))
        ttk.Entry(form, textvariable=self.host_var).grid(row=0, column=1, sticky="ew", pady=(0, 10))
        ttk.Label(form, text="Port").grid(row=0, column=2, sticky="w", padx=(16, 8), pady=(0, 10))
        ttk.Entry(form, textvariable=self.port_var, width=10).grid(row=0, column=3, sticky="ew", pady=(0, 10))

        ttk.Label(form, text="Access key").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(0, 10))
        ttk.Entry(form, textvariable=self.access_key_var).grid(row=1, column=1, columnspan=3, sticky="ew", pady=(0, 10))

        key_buttons = ttk.Frame(form)
        key_buttons.grid(row=2, column=1, columnspan=3, sticky="w", pady=(0, 10))
        ttk.Button(key_buttons, text="Generate key", command=self.generate_access_key).pack(side="left")
        ttk.Button(key_buttons, text="Copy invite link", command=self.copy_invite_link).pack(side="left", padx=(8, 0))

        ttk.Label(form, text="Public URL").grid(row=3, column=0, sticky="w", padx=(0, 8))
        ttk.Entry(form, textvariable=self.public_url_var).grid(row=3, column=1, columnspan=3, sticky="ew")

        urls = ttk.LabelFrame(container, text="Links", padding=16)
        urls.pack(fill="x", pady=(0, 12))
        urls.columnconfigure(1, weight=1)

        ttk.Label(urls, text="Local URL").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 10))
        ttk.Entry(urls, textvariable=self.local_url_var, state="readonly").grid(row=0, column=1, sticky="ew", pady=(0, 10))
        ttk.Button(urls, text="Open", command=self.open_local_url).grid(row=0, column=2, padx=(8, 0), pady=(0, 10))

        ttk.Label(urls, text="Invite URL").grid(row=1, column=0, sticky="w", padx=(0, 8))
        ttk.Entry(urls, textvariable=self.invite_url_var, state="readonly").grid(row=1, column=1, sticky="ew")
        ttk.Button(urls, text="Copy", command=self.copy_invite_link).grid(row=1, column=2, padx=(8, 0))

        actions = ttk.Frame(container)
        actions.pack(fill="x", pady=(0, 12))
        self.start_button = ttk.Button(actions, text="Start server", command=self.start_server)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(actions, text="Stop server", command=self.stop_server)
        self.stop_button.pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Save config", command=self.handle_save_config).pack(side="left", padx=(8, 0))
        ttk.Label(actions, textvariable=self.status_var).pack(side="right")

        logs = ttk.LabelFrame(container, text="Logs", padding=12)
        logs.pack(fill="both", expand=True)
        self.log_widget = ScrolledText(logs, wrap="word", font=("Consolas", 10))
        self.log_widget.pack(fill="both", expand=True)
        self.log_widget.configure(state="disabled")

        self.update_buttons()

    def bind_events(self) -> None:
        for variable in (self.port_var, self.public_url_var, self.access_key_var):
            variable.trace_add("write", lambda *_: self.refresh_urls())

    def refresh_urls(self) -> None:
        port = self.port_var.get().strip() or DEFAULT_PORT
        self.local_url_var.set(local_url_for_port(port))
        public_url = self.public_url_var.get().strip()
        access_key = self.access_key_var.get().strip()
        self.invite_url_var.set(build_invite_url(public_url or self.local_url_var.get(), access_key))

    def append_log(self, message: str) -> None:
        timestamp = time.strftime("%H:%M:%S")
        self.log_widget.configure(state="normal")
        self.log_widget.insert("end", f"[{timestamp}] {message.rstrip()}\n")
        self.log_widget.see("end")
        self.log_widget.configure(state="disabled")

    def log(self, message: str) -> None:
        self.log_queue.put(message)

    def flush_logs(self) -> None:
        while True:
            try:
                message = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.append_log(message)
        self.root.after(LOG_POLL_INTERVAL_MS, self.flush_logs)

    def handle_save_config(self) -> None:
        try:
            self.validate_port(self.port_var.get())
        except ValueError as error:
            messagebox.showerror(APP_TITLE, str(error))
            return
        self.save_config()
        self.status_var.set("Config saved")
        self.log("Configuration saved")

    def update_buttons(self) -> None:
        running = self.server_process is not None and self.server_process.poll() is None
        self.start_button.configure(state="disabled" if running or self.is_starting else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")

    def validate_port(self, raw_value: str) -> int:
        value = raw_value.strip() or DEFAULT_PORT
        try:
            port = int(value)
        except ValueError as error:
            raise ValueError("Port must be a number.") from error
        if port < 1 or port > 65535:
            raise ValueError("Port must be between 1 and 65535.")
        return port

    def generate_access_key(self) -> None:
        self.access_key_var.set(secrets.token_urlsafe(24))
        self.log("Generated a new access key")

    def copy_to_clipboard(self, value: str, label: str) -> None:
        if not value:
            messagebox.showwarning(APP_TITLE, f"{label} is empty.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.status_var.set(f"{label} copied")

    def copy_invite_link(self) -> None:
        self.copy_to_clipboard(self.invite_url_var.get().strip(), "Invite link")

    def open_local_url(self) -> None:
        webbrowser.open(self.local_url_var.get().strip())

    def load_runtime_state(self) -> dict[str, object]:
        return read_json(RUNTIME_STATE_PATH)

    def save_runtime_state(self, payload: dict[str, object]) -> None:
        write_json(RUNTIME_STATE_PATH, payload)

    def run_step(self, command: list[str], description: str) -> None:
        self.log(description)
        process = subprocess.Popen(
            command,
            cwd=PROJECT_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert process.stdout is not None
        for line in process.stdout:
            self.log(line.rstrip())
        exit_code = process.wait()
        if exit_code != 0:
            raise RuntimeError(f"{description} failed with exit code {exit_code}.")

    def ensure_runtime(self) -> Path:
        HOST_RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        bundled = bundled_python()
        if bundled is not None:
            self.log(f"Using bundled Python runtime: {bundled}")
            return bundled

        python_path = runtime_python()
        requirements_hash = file_sha256(REQUIREMENTS_PATH)
        runtime_state = self.load_runtime_state()

        if not python_path.exists():
            self.run_step([sys.executable, "-m", "venv", str(VENV_DIR)], "Creating host virtual environment")

        if runtime_state.get("requirements_hash") != requirements_hash:
            self.run_step([str(python_path), "-m", "pip", "install", "--upgrade", "pip"], "Updating pip in host runtime")
            self.run_step(
                [str(python_path), "-m", "pip", "install", "-r", str(REQUIREMENTS_PATH)],
                "Installing server dependencies",
            )
            self.save_runtime_state({"requirements_hash": requirements_hash})

        return python_path

    def wait_for_health(self, port: int, timeout_seconds: int) -> bool:
        deadline = time.time() + timeout_seconds
        url = f"http://127.0.0.1:{port}/health"
        while time.time() < deadline:
            if self.server_process is not None and self.server_process.poll() is not None:
                return False
            try:
                with urllib.request.urlopen(url, timeout=2) as response:
                    if response.status == 200:
                        return True
            except (urllib.error.URLError, TimeoutError):
                time.sleep(0.5)
        return False

    def read_server_output(self, process: subprocess.Popen[str]) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            self.log(line.rstrip())

    def start_server(self) -> None:
        if self.is_starting or (self.server_process is not None and self.server_process.poll() is None):
            return

        try:
            port = self.validate_port(self.port_var.get())
        except ValueError as error:
            messagebox.showerror(APP_TITLE, str(error))
            return

        self.save_config()
        self.is_starting = True
        self.status_var.set("Starting...")
        self.update_buttons()

        thread = threading.Thread(target=self.start_server_worker, args=(port,), daemon=True)
        thread.start()

    def start_server_worker(self, port: int) -> None:
        host = self.host_var.get().strip() or DEFAULT_HOST
        access_key = self.access_key_var.get().strip()

        try:
            python_path = self.ensure_runtime()
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            if access_key:
                env["CANTEEN_ACCESS_KEY"] = access_key
            else:
                env.pop("CANTEEN_ACCESS_KEY", None)

            command = [
                str(python_path),
                "-m",
                "uvicorn",
                "src.canteen_control.main:app",
                "--host",
                host,
                "--port",
                str(port),
            ]
            self.log("Starting FastAPI server")
            process = subprocess.Popen(
                command,
                cwd=PROJECT_ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            self.server_process = process
            self.last_exit_code = None

            reader = threading.Thread(target=self.read_server_output, args=(process,), daemon=True)
            reader.start()

            healthy = self.wait_for_health(port, HEALTH_TIMEOUT_SECONDS)
            if healthy:
                self.root.after(0, lambda: self.status_var.set(f"Running on {local_url_for_port(str(port))}"))
                self.log("Server is healthy")
            else:
                self.root.after(0, lambda: self.status_var.set("Started, but health check did not confirm readiness"))
                self.log("Health check timeout reached")
        except Exception as error:  # pragma: no cover - defensive UI path
            self.log(f"Start failed: {error}")
            self.root.after(0, lambda: messagebox.showerror(APP_TITLE, str(error)))
            self.root.after(0, lambda: self.status_var.set("Start failed"))
        finally:
            self.is_starting = False
            self.root.after(0, self.update_buttons)

    def stop_server(self) -> None:
        process = self.server_process
        if process is None or process.poll() is not None:
            return

        self.status_var.set("Stopping...")
        self.log("Stopping server")
        process.terminate()

        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.log("Server did not stop in time, killing process")
            process.kill()
            process.wait(timeout=5)

        self.server_process = None
        self.status_var.set("Stopped")
        self.update_buttons()

    def poll_process_state(self) -> None:
        process = self.server_process
        if process is not None:
            exit_code = process.poll()
            if exit_code is not None:
                if self.last_exit_code != exit_code:
                    self.last_exit_code = exit_code
                    self.log(f"Server process exited with code {exit_code}")
                self.server_process = None
                if not self.is_starting:
                    self.status_var.set("Stopped")
                self.update_buttons()
        self.root.after(STATUS_POLL_INTERVAL_MS, self.poll_process_state)

    def on_close(self) -> None:
        if self.server_process is not None and self.server_process.poll() is None:
            should_stop = messagebox.askyesno(
                APP_TITLE,
                "The server is still running. Stop it and close the host control window?",
            )
            if not should_stop:
                return
            self.stop_server()
        self.root.destroy()


def main() -> int:
    root = Tk()
    app = HostControlApp(root)
    app.update_buttons()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
