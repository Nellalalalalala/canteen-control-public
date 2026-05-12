import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"
TEMPLATES_DIR = PACKAGE_DIR / "templates"
RESEARCH_SITE_DIR = ROOT_DIR.parent / "water-senior-wellness-site"
ASSETS_DIR = ROOT_DIR / "assets"
DATA_DIR = ROOT_DIR / "data"
APP_UPDATES_DIR = ROOT_DIR / "app_updates"
DOWNLOADS_DIR = APP_UPDATES_DIR / "downloads"
UPDATE_MANIFEST_PATH = APP_UPDATES_DIR / "manifest.json"

TEMPLATE_PATH = ASSETS_DIR / "production-template.xlsx"
DB_PATH = DATA_DIR / "canteen-control.db"

APP_NAME = "Produktionsliste"

ACCESS_KEY = os.getenv("CANTEEN_ACCESS_KEY", "").strip()
ACCESS_COOKIE_NAME = os.getenv("CANTEEN_ACCESS_COOKIE_NAME", "canteen-control-access")
ACCESS_COOKIE_MAX_AGE = int(os.getenv("CANTEEN_ACCESS_COOKIE_MAX_AGE", "2592000"))
ACCESS_QUERY_PARAM = "access_key"
ACCESS_HEADER_NAME = "X-Canteen-Access-Key"
