"""Catalog categories, directory layout, and data-quality SLA constants."""
from __future__ import annotations

from pathlib import Path

CATEGORIES: dict[int, tuple[str, str]] = {
    8322: ("books", "Nhà Sách Tiki"),
    1789: ("phones_tablets", "Điện Thoại - Máy Tính Bảng"),
    1846: ("laptop_it", "Laptop - Máy Vi Tính - Linh Kiện"),
    1883: ("home_living", "Nhà Cửa - Đời Sống"),
    1815: ("digital_accessories", "Thiết Bị Số - Phụ Kiện Số"),
}

DEFAULT_DATA_DIR = Path("data")
DEFAULT_DBT_DIR = Path("dbt_tiki")
DEFAULT_REPORTS_DIR = Path("reports")

TIKI_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
    ),
    "Accept": "application/json",
}
