from __future__ import annotations

import copy
from datetime import date
from functools import lru_cache
from io import BytesIO
from typing import Any

from openpyxl import load_workbook

from .config import TEMPLATE_PATH

GERMAN_WEEKDAYS = {
    0: "Montag",
    1: "Dienstag",
    2: "Mittwoch",
    3: "Donnerstag",
    4: "Freitag",
    5: "Samstag",
    6: "Sonntag",
}

PRODUCT_ROWS = range(7, 36)
PREVIOUS_DAY_ROWS = range(6, 15)
KITCHEN_DISCARD_ROWS = range(4, 19)

VORTAG_PRODUCT_ROWS = {30, 31, 32, 33, 34}
DISABLED_PRODUCT_ROWS = {35}
PRODUCT_OVERRIDES = {
    30: {"name": "Vortags-Brötchen", "price": 1.8},
    31: {"name": "Vortags-Brötchen warm", "price": 2.5},
    32: {"name": "Vortags-Knuspestange", "price": 1.0},
    33: {"name": "Vortags-Schokobrötchen", "price": 0.8},
    34: {"name": "Vortags-Schokocroissant", "price": 1.0},
}

PRODUCT_FIELDS = [
    {"key": "previous_day", "label": "Vortag", "column": "D"},
    {"key": "pause_1", "label": "1. Pause", "column": "E"},
    {"key": "pause_2", "label": "2. Pause", "column": "F"},
    {"key": "pause_3", "label": "3. Pause", "column": "G"},
    {"key": "sold", "label": "Verkauft", "column": "D"},
    {"key": "chilled", "label": "Gekühlt", "column": "J"},
    {"key": "discarded", "label": "Abgeschrieben", "column": "K"},
    {"key": "article_report", "label": "Artikelbericht", "column": "M"},
]

COUNT_PACK_SIZES = {
    "durst": 12,
    "milkdrink": 20,
}

COUNT_SECTIONS = {
    "morning": {
        "durst": {"row": 50, "pack_size": COUNT_PACK_SIZES["durst"]},
        "milkdrink": {"row": 52, "pack_size": COUNT_PACK_SIZES["milkdrink"]},
    },
    "afternoon": {
        "durst": {"row": 64, "pack_size": COUNT_PACK_SIZES["durst"]},
        "milkdrink": {"row": 66, "pack_size": COUNT_PACK_SIZES["milkdrink"]},
    },
}


def parse_iso_date(value: str) -> date:
    return date.fromisoformat(value)


def german_weekday(record_date: str) -> str:
    return GERMAN_WEEKDAYS[parse_iso_date(record_date).weekday()]


def display_date(record_date: str) -> str:
    return parse_iso_date(record_date).strftime("%d.%m.%Y")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def coerce_int(value: Any) -> int:
    if value in (None, "", False):
        return 0
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return 0


def coerce_float(value: Any) -> float:
    if value in (None, "", False):
        return 0.0
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return 0.0


def compute_product_metrics(product: dict[str, Any]) -> dict[str, Any]:
    if product.get("vortag_only") or product.get("row") in VORTAG_PRODUCT_ROWS:
        previous_day = coerce_int(product.get("previous_day"))
        discarded = coerce_int(product.get("discarded"))
        return {
            "previous_day": previous_day,
            "pause_total": 0,
            "produced_total": previous_day,
            "sold": 0,
            "available": 0,
            "difference_units": 0,
            "difference_euro": 0.0,
            "discarded": discarded,
        }

    previous_day = coerce_int(product.get("previous_day"))
    pause_total = (
        coerce_int(product.get("pause_1"))
        + coerce_int(product.get("pause_2"))
        + coerce_int(product.get("pause_3"))
    )
    produced_total = previous_day + pause_total
    chilled = coerce_int(product.get("chilled"))
    discarded = coerce_int(product.get("discarded"))
    sold = produced_total - chilled - discarded
    article_report = coerce_int(product.get("article_report"))
    available = produced_total - sold - chilled - discarded
    difference_units = article_report - sold
    difference_euro = round(coerce_float(product.get("price")) * difference_units, 2)
    return {
        "previous_day": previous_day,
        "pause_total": pause_total,
        "produced_total": produced_total,
        "sold": sold,
        "available": available,
        "difference_units": difference_units,
        "difference_euro": difference_euro,
    }


def compute_count_metrics(section: dict[str, Any], pack_size: int) -> dict[str, int]:
    garage_cases = coerce_int(section.get("garage_cases"))
    marketing_room_cases = coerce_int(section.get("marketing_room_cases"))
    mensa_cases = coerce_int(section.get("mensa_cases"))
    mensa_single_packs = coerce_int(section.get("mensa_single_packs"))
    garage_total = garage_cases * pack_size
    marketing_room_total = marketing_room_cases * pack_size
    mensa_cases_total = mensa_cases * pack_size
    mensa_total = mensa_cases_total + mensa_single_packs
    return {
        "garage_total": garage_total,
        "marketing_room_total": marketing_room_total,
        "mensa_cases_total": mensa_cases_total,
        "mensa_total": mensa_total,
        "total": garage_total + marketing_room_total + mensa_total,
    }


def build_kitchen_discards(products: list[dict[str, Any]], capacity: int) -> list[dict[str, Any]]:
    discards: list[dict[str, Any]] = []

    for product in products:
        quantity = coerce_int(product.get("discarded"))
        if quantity <= 0:
            continue

        discards.append(
            {
                "id": f"kitchen-{len(discards)}",
                "product_name": clean_text(product.get("name")),
                "quantity": quantity,
            }
        )

        if len(discards) >= capacity:
            break

    while len(discards) < capacity:
        discards.append(
            {
                "id": f"kitchen-{len(discards)}",
                "product_name": "",
                "quantity": 0,
            }
        )

    return discards


@lru_cache(maxsize=1)
def load_template_definition() -> dict[str, Any]:
    workbook = load_workbook(TEMPLATE_PATH)
    main_sheet = workbook["Produktionsliste"]
    oven_sheet = workbook["Aufbackliste alt"]

    products: list[dict[str, Any]] = []
    for row in PRODUCT_ROWS:
        if row in DISABLED_PRODUCT_ROWS:
            continue
        override = PRODUCT_OVERRIDES.get(row, {})
        name = clean_text(override.get("name") or main_sheet[f"A{row}"].value)
        if not name:
            continue
        products.append(
            {
                "id": f"product-{row}",
                "row": row,
                "name": name,
                "price": coerce_float(override.get("price", main_sheet[f"B{row}"].value)),
                "vortag_only": row in VORTAG_PRODUCT_ROWS,
            }
        )

    previous_day_items: list[dict[str, Any]] = []
    for row in PREVIOUS_DAY_ROWS:
        name = clean_text(oven_sheet[f"A{row}"].value)
        if not name:
            continue
        previous_day_items.append(
            {
                "id": f"previous-{row}",
                "row": row,
                "name": name,
            }
        )

    return {
        "product_fields": PRODUCT_FIELDS,
        "products": products,
        "previous_day_items": previous_day_items,
        "count_sections": COUNT_SECTIONS,
        "kitchen_discard_capacity": len(list(KITCHEN_DISCARD_ROWS)),
    }


def build_default_record(record_date: str) -> dict[str, Any]:
    template_definition = load_template_definition()
    return {
        "date": record_date,
        "responsible": "",
        "supervisors": {
            "early_sale": "",
            "production": "",
            "purchase": "",
            "rewe": "",
            "controlling": "",
        },
        "products": [
            {
                "id": product["id"],
                "row": product["row"],
                "name": product["name"],
                "price": product["price"],
                "vortag_only": product.get("vortag_only", False),
                "previous_day": 0,
                "pause_1": 0,
                "pause_2": 0,
                "pause_3": 0,
                "sold": 0,
                "chilled": 0,
                "discarded": 0,
                "article_report": 0,
            }
            for product in template_definition["products"]
        ],
        "counts": {
            "morning": {
                "durst": {
                    "garage_cases": 0,
                    "marketing_room_cases": 0,
                    "mensa_cases": 0,
                    "mensa_single_packs": 0,
                },
                "milkdrink": {
                    "garage_cases": 0,
                    "marketing_room_cases": 0,
                    "mensa_cases": 0,
                    "mensa_single_packs": 0,
                },
            },
            "afternoon": {
                "durst": {
                    "garage_cases": 0,
                    "marketing_room_cases": 0,
                    "mensa_cases": 0,
                    "mensa_single_packs": 0,
                },
                "milkdrink": {
                    "garage_cases": 0,
                    "marketing_room_cases": 0,
                    "mensa_cases": 0,
                    "mensa_single_packs": 0,
                },
            },
        },
        "previous_day_taken": [
            {
                "id": item["id"],
                "row": item["row"],
                "name": item["name"],
                "quantity": 0,
            }
            for item in template_definition["previous_day_items"]
        ],
        "kitchen_discards": [
            {
                "id": f"kitchen-{index}",
                "product_name": "",
                "quantity": 0,
            }
            for index in range(template_definition["kitchen_discard_capacity"])
        ],
    }


def normalize_record(record_date: str, payload: dict[str, Any] | None) -> dict[str, Any]:
    record = build_default_record(record_date)
    if not payload:
        return record

    record["responsible"] = clean_text(payload.get("responsible"))

    supervisors = payload.get("supervisors") or {}
    record["supervisors"] = {
        "early_sale": clean_text(supervisors.get("early_sale")),
        "production": clean_text(supervisors.get("production")),
        "purchase": clean_text(supervisors.get("purchase")),
        "rewe": clean_text(supervisors.get("rewe")),
        "controlling": clean_text(supervisors.get("controlling")),
    }

    payload_products = {
        item.get("id"): item for item in (payload.get("products") or []) if item.get("id")
    }
    for product in record["products"]:
        incoming = payload_products.get(product["id"], {})
        fixed_price = PRODUCT_OVERRIDES.get(product["row"], {}).get("price")
        product["price"] = coerce_float(fixed_price if fixed_price is not None else incoming.get("price", product["price"]))
        for field in ("previous_day", "pause_1", "pause_2", "pause_3", "chilled", "discarded", "article_report"):
            product[field] = coerce_int(incoming.get(field, product[field]))
        product["sold"] = compute_product_metrics(product)["sold"]

    counts = payload.get("counts") or {}
    for period_key in ("morning", "afternoon"):
        period = counts.get(period_key) or {}
        for section_key in ("durst", "milkdrink"):
            section = period.get(section_key) or {}
            pack_size = COUNT_PACK_SIZES[section_key]
            legacy_garage = coerce_int(section.get("garage"))
            legacy_marketing_room = coerce_int(section.get("marketing_room"))
            legacy_mensa = coerce_int(section.get("mensa"))
            mensa_single_packs = section.get("mensa_single_packs")
            if mensa_single_packs in (None, ""):
                mensa_single_packs = section.get("single_packs")
            if mensa_single_packs in (None, ""):
                mensa_single_packs = legacy_mensa % pack_size
            record["counts"][period_key][section_key] = {
                "garage_cases": coerce_int(section.get("garage_cases"))
                if section.get("garage_cases") not in (None, "")
                else legacy_garage // pack_size,
                "marketing_room_cases": coerce_int(section.get("marketing_room_cases"))
                if section.get("marketing_room_cases") not in (None, "")
                else legacy_marketing_room // pack_size,
                "mensa_cases": coerce_int(section.get("mensa_cases"))
                if section.get("mensa_cases") not in (None, "")
                else legacy_mensa // pack_size,
                "mensa_single_packs": coerce_int(mensa_single_packs),
            }

    record["kitchen_discards"] = build_kitchen_discards(
        record["products"],
        len(record["kitchen_discards"]),
    )

    return record


def augment_record(record: dict[str, Any]) -> dict[str, Any]:
    enriched = copy.deepcopy(record)
    discarded_total = 0
    difference_total = 0.0

    for product in enriched["products"]:
        metrics = compute_product_metrics(product)
        product["metrics"] = metrics
        discarded_total += coerce_int(product.get("discarded"))
        difference_total += metrics["difference_euro"]

    for period_key in ("morning", "afternoon"):
        for section_key in ("durst", "milkdrink"):
            section = enriched["counts"][period_key][section_key]
            section["metrics"] = compute_count_metrics(section, COUNT_PACK_SIZES[section_key])

    enriched["kitchen_discards"] = build_kitchen_discards(
        enriched["products"],
        len(enriched["kitchen_discards"]),
    )
    enriched["summary"] = {
        "discarded_total": discarded_total,
        "difference_total": round(difference_total, 2),
    }
    enriched["weekday"] = german_weekday(enriched["date"])
    enriched["display_date"] = display_date(enriched["date"])
    return enriched


def write_count_section(sheet: Any, row: int, values: dict[str, Any], pack_size: int) -> int:
    garage_cases = coerce_int(values.get("garage_cases"))
    marketing_room_cases = coerce_int(values.get("marketing_room_cases"))
    mensa_cases = coerce_int(values.get("mensa_cases"))
    mensa_single_packs = coerce_int(values.get("mensa_single_packs"))
    metrics = compute_count_metrics(values, pack_size)

    for column in ("B", "D", "E", "F", "G", "I", "K", "L", "M"):
        sheet[f"{column}{row}"] = None

    sheet[f"B{row}"] = garage_cases
    sheet[f"D{row}"] = metrics["garage_total"]
    sheet[f"E{row}"] = marketing_room_cases
    sheet[f"F{row}"] = metrics["marketing_room_total"]
    sheet[f"G{row}"] = mensa_cases
    sheet[f"I{row}"] = metrics["mensa_cases_total"]
    sheet[f"L{row}"] = mensa_single_packs
    sheet[f"M{row}"] = metrics["total"]
    return metrics["total"]


def reconfigure_count_sheet_layout(sheet: Any) -> None:
    for merged_range in (
        "K50:L50",
        "K52:L52",
        "K64:L64",
        "K66:L66",
    ):
        if any(str(cell_range) == merged_range for cell_range in sheet.merged_cells.ranges):
            sheet.unmerge_cells(merged_range)

    for cell in ("L50", "L52", "L64", "L66"):
        reference = sheet[f"K{cell[1:]}"]
        sheet[cell]._style = copy.copy(reference._style)
        if reference.font:
            sheet[cell].font = copy.copy(reference.font)
        if reference.fill:
            sheet[cell].fill = copy.copy(reference.fill)
        if reference.border:
            sheet[cell].border = copy.copy(reference.border)
        if reference.alignment:
            sheet[cell].alignment = copy.copy(reference.alignment)
        if reference.protection:
            sheet[cell].protection = copy.copy(reference.protection)
        if reference.number_format:
            sheet[cell].number_format = reference.number_format


def configure_main_sheet_headers(sheet: Any) -> None:
    sheet["D5"] = "Vortag"
    sheet["L5"] = "Verkauft"
    sheet["N5"] = "Differenz in Stück"
    sheet["A48"] = "Vormittag"
    sheet["B48"] = "Garage"
    sheet["E48"] = "Marketingraum"
    sheet["G48"] = "Mensa"
    sheet["M48"] = "Gesamt"
    sheet["A62"] = "Nachmittag"
    sheet["B62"] = "Garage"
    sheet["E62"] = "Marketingraum"
    sheet["G62"] = "Mensa"
    sheet["M62"] = "Gesamt"

    for header_row, pack_label in ((49, "x12"), (51, "x20"), (63, "x12"), (65, "x20")):
        sheet[f"B{header_row}"] = "Kisten"
        sheet[f"D{header_row}"] = pack_label
        sheet[f"E{header_row}"] = "Kisten"
        sheet[f"F{header_row}"] = pack_label
        sheet[f"G{header_row}"] = "Kisten"
        sheet[f"I{header_row}"] = pack_label
        sheet[f"K{header_row}"] = "einzelne Päckchen"
        sheet[f"M{header_row}"] = "Gesamt"

    for row in range(53, 61):
        for column in ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"):
            sheet[f"{column}{row}"] = None
    for row in range(67, 71):
        for column in ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"):
            sheet[f"{column}{row}"] = None


def is_crossed_cell(sheet: Any, cell_ref: str) -> bool:
    border = sheet[cell_ref].border
    return bool(border.diagonalUp or border.diagonalDown or getattr(border.diagonal, "style", None))


def write_main_sheet_value(sheet: Any, cell_ref: str, value: Any) -> None:
    if is_crossed_cell(sheet, cell_ref):
        sheet[cell_ref] = None
        return
    sheet[cell_ref] = value


def export_workbook(record: dict[str, Any]) -> bytes:
    workbook = load_workbook(TEMPLATE_PATH)
    workbook.calculation.forceFullCalc = True
    record = augment_record(record)

    main_sheet = workbook["Produktionsliste"]
    main_sheet["A2"] = f"Datum:{record['display_date']}"
    main_sheet["B2"] = f"Wochentag: {record['weekday']}"
    main_sheet["J2"] = f"Verantwortlich: {record['responsible']}"
    reconfigure_count_sheet_layout(main_sheet)
    configure_main_sheet_headers(main_sheet)

    for product in record["products"]:
        row = product["row"]
        metrics = compute_product_metrics(product)
        main_sheet[f"A{row}"] = product["name"]
        main_sheet[f"B{row}"] = coerce_float(product["price"])
        if product.get("vortag_only") or row in VORTAG_PRODUCT_ROWS:
            for column in ("D", "E", "F", "G", "I", "J", "K", "L", "M", "N", "O"):
                main_sheet[f"{column}{row}"] = None
            write_main_sheet_value(main_sheet, f"D{row}", coerce_int(product["previous_day"]))
            write_main_sheet_value(main_sheet, f"K{row}", coerce_int(product["discarded"]))
            write_main_sheet_value(main_sheet, f"L{row}", coerce_int(product["article_report"]))
            continue

        write_main_sheet_value(main_sheet, f"D{row}", coerce_int(product["previous_day"]))
        write_main_sheet_value(main_sheet, f"E{row}", coerce_int(product["pause_1"]))
        write_main_sheet_value(main_sheet, f"F{row}", coerce_int(product["pause_2"]))
        write_main_sheet_value(main_sheet, f"G{row}", coerce_int(product["pause_3"]))
        write_main_sheet_value(main_sheet, f"I{row}", metrics["pause_total"])
        write_main_sheet_value(main_sheet, f"J{row}", coerce_int(product["chilled"]))
        write_main_sheet_value(main_sheet, f"K{row}", coerce_int(product["discarded"]))
        write_main_sheet_value(main_sheet, f"L{row}", metrics["sold"])
        write_main_sheet_value(main_sheet, f"M{row}", coerce_int(product["article_report"]))
        write_main_sheet_value(main_sheet, f"N{row}", metrics["difference_units"])
        write_main_sheet_value(main_sheet, f"O{row}", metrics["difference_euro"])

    for row in DISABLED_PRODUCT_ROWS:
        for column in ("A", "B", "D", "E", "F", "G", "I", "J", "K", "L", "M", "N", "O"):
            main_sheet[f"{column}{row}"] = None

    for cell in ("B37", "B38", "B39", "B40", "B41"):
        main_sheet[cell] = None
    main_sheet["D37"] = record["supervisors"]["early_sale"]
    main_sheet["D38"] = record["supervisors"]["production"]
    main_sheet["D39"] = record["supervisors"]["purchase"]
    main_sheet["D40"] = record["supervisors"]["rewe"]
    main_sheet["D41"] = record["supervisors"]["controlling"]

    morning_durst_total = write_count_section(
        main_sheet, 50, record["counts"]["morning"]["durst"], COUNT_PACK_SIZES["durst"]
    )
    morning_milkdrink_total = write_count_section(
        main_sheet, 52, record["counts"]["morning"]["milkdrink"], COUNT_PACK_SIZES["milkdrink"]
    )
    afternoon_durst_total = write_count_section(
        main_sheet, 64, record["counts"]["afternoon"]["durst"], COUNT_PACK_SIZES["durst"]
    )
    afternoon_milkdrink_total = write_count_section(
        main_sheet, 66, record["counts"]["afternoon"]["milkdrink"], COUNT_PACK_SIZES["milkdrink"]
    )

    main_sheet["D22"] = morning_durst_total
    main_sheet["D23"] = morning_milkdrink_total
    main_sheet["J22"] = afternoon_durst_total
    main_sheet["J23"] = afternoon_milkdrink_total
    main_sheet["L22"] = morning_durst_total - afternoon_durst_total
    main_sheet["L23"] = morning_milkdrink_total - afternoon_milkdrink_total

    kitchen_sheet = workbook["Abschreibungsliste Küche"]
    kitchen_sheet["A2"] = f"Datum:{record['display_date']}"
    for offset, row in enumerate(KITCHEN_DISCARD_ROWS):
        item = record["kitchen_discards"][offset]
        kitchen_sheet[f"A{row}"] = item["product_name"]
        quantity = coerce_int(item["quantity"])
        kitchen_sheet[f"B{row}"] = quantity if quantity else None

    oven_sheet = workbook["Aufbackliste alt"]
    oven_sheet["A3"] = f"Datum: {record['display_date']}"
    for item in record["previous_day_taken"]:
        quantity = coerce_int(item["quantity"])
        oven_sheet[f"B{item['row']}"] = quantity if quantity else None
    oven_sheet["E6"] = sum(coerce_int(item["quantity"]) for item in record["previous_day_taken"])

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
