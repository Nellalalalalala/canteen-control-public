# Canteen Control

Canteen Control is a FastAPI-based production, discard and control sheet for a school or office canteen.  
The server stores records in SQLite, renders the full web UI itself, and exports filled Excel workbooks based on `assets/production-template.xlsx`.

The repository also contains:

- the web client served by FastAPI;
- a shared native shell used by desktop and mobile wrappers;
- Android / desktop client packaging;
- portable host launchers for office PCs;
- Windows and Linux host installer build scripts.

## Features

- date-based production records stored in SQLite;
- Excel export back into the original workbook layout;
- access-key protected server mode for public HTTPS publishing;
- Tailscale Funnel friendly deployment flow;
- Android, desktop and PWA shells;
- host migration/install packages that can carry the current server snapshot.

## Repository Layout

```text
src/canteen_control/        FastAPI app, templates, styles, workbook export
assets/                     Excel template and static assets
native-shell/               shared shell used by desktop/mobile wrappers
desktop-client/             Electron desktop wrapper
android-client/             Capacitor Android/iOS wrapper workspace
host-control/               host launchers for office/server PCs
scripts/                    build and release automation
app_updates/                update manifest and downloadable client artifacts
data/                       local runtime data (ignored by git by default)
host-dist/                  generated installer output (ignored by git)
```

## Local Development

### Requirements

- Python 3.11+ recommended
- Node.js 20+ for desktop/mobile packaging
- Java 17 + Android SDK for Android builds
- Go 1.22+ for Windows installer bootstrap builds

### Start the local server

```bash
cd canteen-control
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.canteen_control.main:app --host 0.0.0.0 --port 8010
```

After startup:

- local: `http://127.0.0.1:8010`
- LAN: `http://<your-computer-ip>:8010`

Health endpoint:

```bash
curl http://127.0.0.1:8010/health
```

## Access-Key Protected Hosting

If the server is published through Tailscale Funnel or another public tunnel, set `CANTEEN_ACCESS_KEY` before starting FastAPI:

```bash
export CANTEEN_ACCESS_KEY="$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(24))
PY
)"
uvicorn src.canteen_control.main:app --host 0.0.0.0 --port 8010
```

Invite URL format:

```text
https://<public-host>/?access_key=<same-access-key>
```

The app accepts the access key through query string, cookie or `X-Canteen-Access-Key`.

## Native Clients

The native shells use `native-shell/runtime-config.js`.

The committed file is intentionally sanitized for GitHub.  
Before building a real release, generate a real runtime config:

```bash
export CANTEEN_DEFAULT_INVITE_URL='https://<host>.ts.net/?access_key=<key>'
export CANTEEN_FALLBACK_SERVER_URLS='https://<fallback-host>'
node scripts/write_runtime_config.mjs
```

There is also a template file:

- `native-shell/runtime-config.example.js`

### Desktop client

```bash
cd desktop-client
npm install
npm run dist
```

Windows target preparation:

```bash
cd desktop-client
npm install
npm run dist:win
python3 ../scripts/create_windows_client_setup.py
```

### Android client

```bash
cd android-client
npm install
npx cap sync android
cd android
./gradlew assembleDebug
```

### iOS workspace

```bash
cd android-client
npm install
npx cap sync ios
npx cap open ios
```

Final iOS builds still require macOS + Xcode.

## Host Installers

The repository contains release builders for office/server host packages.

### Windows host artifacts

- `scripts/create_windows_host_bundle.py`
  Creates a portable Windows host bundle with embedded Python and bundled Tailscale installer.
- `scripts/create_windows_migration_installer.py`
  Creates a self-extracting Windows `.exe` that unpacks the latest host snapshot and launches it.

Typical output:

- `host-dist/canteen-control-host-windows-<version>.zip`
- `host-dist/canteen-control-host-migration-<version>.exe`

### Linux host artifacts

- `scripts/create_linux_host_bundle.py`
  Creates a portable Linux host tarball.
- `scripts/create_linux_host_installer.py`
  Creates distro-oriented Linux self-extracting installers.

Typical output:

- `host-dist/canteen-control-host-linux-<version>.tar.gz`
- `host-dist/canteen-control-host-linux-generic-<version>.run`
- `host-dist/canteen-control-host-linux-ubuntu-debian-<version>.run`
- `host-dist/canteen-control-host-linux-fedora-rhel-<version>.run`
- `host-dist/canteen-control-host-linux-arch-<version>.run`

### Build the full host release matrix

```bash
export CANTEEN_HOST_BIND='0.0.0.0'
export CANTEEN_HOST_PORT='8010'
export CANTEEN_PUBLIC_URL='https://your-office-host.ts.net/'
export CANTEEN_ACCESS_KEY='replace-me'
python3 scripts/build_host_release_matrix.py
```

This generates all current Linux and Windows host installers and writes:

- `host-dist/host-release-checksums.txt`

## How the Host Packages Work

The host packages are meant for the office PC that should store the data and serve the FastAPI app.

They include the local snapshot of:

- `src/`
- `assets/`
- `data/`
- `app_updates/`

That means a release build can carry the current database and downloadable client artifacts from the machine where you build it.

### Important behavior

- Windows host migration installer unpacks a fresh snapshot and launches the newest extracted host bundle.
- Linux host installers unpack into `~/.local/share/CanteenControlHost` by default.
- The host launcher stores runtime config in `.host-runtime/`.
- Defaults such as `public_url` and `access_key` can be injected at build time through environment variables.

## Git / GitHub Notes

This repository is prepared to be pushed to GitHub as source code, not as a binary dump.

### Ignored by git on purpose

- runtime database files in `data/`
- downloadable release binaries in `app_updates/downloads/`
- generated installers in `host-dist/`
- local virtualenvs, node modules, Android build output, payload caches
- real runtime config copies that may contain office URLs and access keys

### Recommended GitHub workflow

1. Keep source code, templates and scripts in git.
2. Keep live database and built binaries out of git.
3. Build release artifacts locally or in CI.
4. Publish `.exe`, `.run`, `.tar.gz`, `.apk` and client installers as GitHub Releases assets.
5. Keep real office URLs and access keys out of the repository.

### Included GitHub Actions workflow

The repository now ships with:

- `.github/workflows/ci-and-host-releases.yml`
- `.github/workflows/client-releases.yml`

Behavior:

- on every push / pull request: validates Python and frontend syntax;
- on `workflow_dispatch`: builds the full host release matrix and uploads artifacts;
- on `v*` tags: builds the host release matrix and publishes the artifacts into a GitHub Release automatically.

Client workflow behavior:

- on `workflow_dispatch`: builds Linux desktop zip, Windows desktop installers and Android debug APK;
- on `v*` tags: uploads those client artifacts to the GitHub Release as well.

Optional GitHub repository variables for preconfigured client builds:

- `CANTEEN_DEFAULT_INVITE_URL`
- `CANTEEN_FALLBACK_SERVER_URLS`

### Typical first push

```bash
git remote add origin <your-github-repo-url>
git push -u origin main
```

### Typical tagged release

```bash
git tag v0.2.1
git push origin main --tags
```

## Data and Secrets

- `data/canteen-control.db` is ignored by default.
- `native-shell/runtime-config.js` in git is sanitized.
- If you need a live office snapshot inside installers, keep the real DB locally and run the release builders from that machine.

## Useful Commands

Run Python syntax checks:

```bash
python3 -m py_compile \
  src/canteen_control/main.py \
  src/canteen_control/config.py \
  src/canteen_control/workbook.py \
  host-control/host_control.py \
  host-control/windows_host_console.py
```

Check frontend shell syntax:

```bash
node --check src/canteen_control/static/app.js
node --check native-shell/shell.js
```

## License

MIT. See `LICENSE`.
