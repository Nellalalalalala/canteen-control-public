from __future__ import annotations

import hmac
import json
from contextlib import asynccontextmanager
from datetime import date, datetime
from io import BytesIO
from urllib.parse import urlencode, urlsplit, urlunsplit

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import (
    ACCESS_COOKIE_MAX_AGE,
    ACCESS_COOKIE_NAME,
    ACCESS_HEADER_NAME,
    ACCESS_KEY,
    ACCESS_QUERY_PARAM,
    APP_NAME,
    DATA_DIR,
    DB_PATH,
    DOWNLOADS_DIR,
    RESEARCH_SITE_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    UPDATE_MANIFEST_PATH,
)
from .storage import RecordStorage
from .workbook import (
    augment_record,
    build_default_record,
    export_workbook,
    load_template_definition,
    normalize_record,
)

storage = RecordStorage(DB_PATH)
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
PUBLIC_PATHS = {"/health"}
PUBLIC_PATH_PREFIXES = ("/senior-wellness-water",)


def build_static_asset_version() -> str:
    mtimes = [path.stat().st_mtime_ns for path in STATIC_DIR.rglob("*") if path.is_file()]
    return format(max(mtimes, default=0), "x")


STATIC_ASSET_VERSION = build_static_asset_version()


def validate_record_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Invalid record date.") from error


@asynccontextmanager
async def lifespan(_: FastAPI):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    UPDATE_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    storage.init()
    yield


app = FastAPI(title=APP_NAME, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/downloads", StaticFiles(directory=str(DOWNLOADS_DIR), check_dir=False), name="downloads")
if RESEARCH_SITE_DIR.exists():
    app.mount(
        "/senior-wellness-water",
        StaticFiles(directory=str(RESEARCH_SITE_DIR), html=True),
        name="senior-wellness-water",
    )


def access_key_valid(candidate: str | None) -> bool:
    if not ACCESS_KEY:
        return True
    if not candidate:
        return False
    return hmac.compare_digest(candidate, ACCESS_KEY)


def request_uses_https(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    if forwarded_proto:
        return forwarded_proto.split(",", maxsplit=1)[0].strip() == "https"
    return request.url.scheme == "https"


def set_access_cookie(response: Response, request: Request) -> None:
    secure_cookie = request_uses_https(request)
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=ACCESS_KEY,
        max_age=ACCESS_COOKIE_MAX_AGE,
        httponly=True,
        samesite="none" if secure_cookie else "lax",
        secure=secure_cookie,
        path="/",
    )


def sanitize_next_path(value: str | None) -> str:
    if not value:
        return "/"
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc:
        return "/"
    if not parsed.path.startswith("/") or parsed.path.startswith("//"):
        return "/"
    return urlunsplit(("", "", parsed.path, parsed.query, ""))


def request_target_without_access_key(request: Request) -> str:
    query_items = [(key, value) for key, value in request.query_params.multi_items() if key != ACCESS_QUERY_PARAM]
    query = urlencode(query_items, doseq=True)
    target = request.url.path
    if query:
        target = f"{target}?{query}"
    return sanitize_next_path(target)


def redacted_login_url(request: Request, invalid: bool = False) -> str:
    params: list[tuple[str, str]] = [("next", request_target_without_access_key(request))]
    if invalid:
        params.append(("error", "1"))
    return f"/auth/login?{urlencode(params)}"


def wants_html(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return request.url.path == "/" or "text/html" in accept


def unauthorized_response(request: Request, invalid: bool = False):
    if wants_html(request):
        return RedirectResponse(url=redacted_login_url(request, invalid=invalid), status_code=303)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Access key required."}, status_code=401)
    return PlainTextResponse("Access key required.", status_code=401)


def build_asset_query(access_key: str | None = None) -> str:
    params: list[tuple[str, str]] = [("v", STATIC_ASSET_VERSION)]
    if access_key_valid(access_key) and access_key:
        params.append((ACCESS_QUERY_PARAM, access_key))
    return f"?{urlencode(params)}"


def load_update_manifest() -> dict[str, object]:
    if not UPDATE_MANIFEST_PATH.exists():
        return {"generated_at": None, "releases": {}}

    try:
        payload = json.loads(UPDATE_MANIFEST_PATH.read_text(encoding="utf-8"))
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


def build_update_manifest_payload(request: Request) -> dict[str, object]:
    manifest = load_update_manifest()
    payload: dict[str, object] = {
        "generated_at": manifest.get("generated_at"),
        "releases": {},
    }
    base_url = str(request.base_url).rstrip("/")

    for platform, release in manifest.get("releases", {}).items():
        if not isinstance(platform, str) or not isinstance(release, dict):
            continue

        normalized = {
            key: value
            for key, value in release.items()
            if key
            in {
                "version",
                "filename",
                "url",
                "sha256",
                "published_at",
                "notes",
                "mime_type",
                "description",
                "channel",
            }
            and value is not None
        }

        download_url = normalized.get("url")
        if isinstance(download_url, str) and download_url.startswith("/"):
            normalized["absolute_url"] = f"{base_url}{download_url}"

        payload["releases"][platform] = normalized

    return payload


@app.middleware("http")
async def require_access_key(request: Request, call_next):
    if (
        not ACCESS_KEY
        or request.url.path in PUBLIC_PATHS
        or request.url.path.startswith("/auth/")
        or any(request.url.path.startswith(prefix) for prefix in PUBLIC_PATH_PREFIXES)
    ):
        return await call_next(request)

    query_key = request.query_params.get(ACCESS_QUERY_PARAM)
    header_key = request.headers.get(ACCESS_HEADER_NAME)
    cookie_key = request.cookies.get(ACCESS_COOKIE_NAME)

    query_valid = access_key_valid(query_key)
    header_valid = access_key_valid(header_key)
    cookie_valid = access_key_valid(cookie_key)

    if not (query_valid or header_valid or cookie_valid):
        invalid_attempt = any([query_key, header_key, cookie_key])
        return unauthorized_response(request, invalid=invalid_attempt)

    response = await call_next(request)
    if query_valid or header_valid:
        set_access_cookie(response, request)
    return response


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    access_key = request.query_params.get(ACCESS_QUERY_PARAM)
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_name": APP_NAME,
            "asset_query": build_asset_query(access_key),
        },
    )


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@app.get("/auth/login", response_class=HTMLResponse)
async def login_page(
    request: Request,
    next: str = "/",
    error: str | None = None,
) -> Response:
    next_path = sanitize_next_path(next)
    if not ACCESS_KEY or access_key_valid(request.cookies.get(ACCESS_COOKIE_NAME)):
        return RedirectResponse(url=next_path, status_code=303)

    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "app_name": APP_NAME,
            "next_path": next_path,
            "show_error": bool(error),
        },
        status_code=401 if error else 200,
    )


@app.post("/auth/login")
async def login_submit(
    request: Request,
    access_key: str = Form(""),
    next: str = Form("/"),
) -> Response:
    next_path = sanitize_next_path(next)
    if not ACCESS_KEY:
        return RedirectResponse(url=next_path, status_code=303)

    if not access_key_valid(access_key):
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "app_name": APP_NAME,
                "next_path": next_path,
                "show_error": True,
            },
            status_code=401,
        )

    response = RedirectResponse(url=next_path, status_code=303)
    set_access_cookie(response, request)
    return response


@app.post("/auth/logout")
async def logout(next: str = Form("/auth/login")) -> RedirectResponse:
    next_path = sanitize_next_path(next) if ACCESS_KEY else "/"
    response = RedirectResponse(url=next_path, status_code=303)
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
    return response


@app.get("/api/config")
async def get_config() -> JSONResponse:
    return JSONResponse(
        {
            "app_name": APP_NAME,
            "template": load_template_definition(),
        }
    )


@app.get("/api/app-updates")
async def get_app_updates(request: Request) -> JSONResponse:
    return JSONResponse(
        build_update_manifest_payload(request),
        headers={
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/records")
async def list_records() -> JSONResponse:
    return JSONResponse({"items": storage.list_records()})


@app.get("/api/records/{record_date}")
async def get_record(record_date: str) -> JSONResponse:
    validated_date = validate_record_date(record_date)
    stored = storage.load_record(validated_date)
    record = normalize_record(validated_date, stored) if stored else build_default_record(validated_date)
    return JSONResponse({"record": augment_record(record)})


@app.put("/api/records/{record_date}")
async def save_record(record_date: str, request: Request) -> JSONResponse:
    validated_date = validate_record_date(record_date)
    payload = await request.json()
    record = normalize_record(validated_date, payload)
    metadata = storage.save_record(validated_date, record)
    return JSONResponse({"record": augment_record(record), "meta": metadata})


@app.delete("/api/records/{record_date}")
async def delete_record(record_date: str) -> JSONResponse:
    validated_date = validate_record_date(record_date)
    if not storage.delete_record(validated_date):
        raise HTTPException(status_code=404, detail="Record not found.")
    return JSONResponse({"deleted": True, "date": validated_date})


@app.get("/api/records/{record_date}/export")
async def export_record(record_date: str) -> StreamingResponse:
    validated_date = validate_record_date(record_date)
    stored = storage.load_record(validated_date)
    if stored is None:
        raise HTTPException(status_code=404, detail="Record not found.")

    record = normalize_record(validated_date, stored)
    workbook_bytes = export_workbook(record)
    export_stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = f"Produktionsliste-{validated_date}-{export_stamp}.xlsx"

    return StreamingResponse(
        BytesIO(workbook_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )
