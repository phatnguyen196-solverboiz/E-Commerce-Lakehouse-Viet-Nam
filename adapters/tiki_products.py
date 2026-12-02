"""crawlkit adapter for Tiki product catalog listings across 5 major VN categories."""
from __future__ import annotations

import os
from datetime import date
from urllib.parse import parse_qs, urlparse

from crawlkit import Adapter, RawResponse
from pydantic import BaseModel

from tiki_lakehouse.config import CATEGORIES, TIKI_HEADERS

LISTING_URL = (
    "https://tiki.vn/api/personalish/v1/blocks/listings"
    "?limit=40&category={cat_id}&page={page}"
)


class TikiProduct(BaseModel):
    product_id: int
    sku: str = ""
    name: str
    category_id: int
    category_slug: str
    category_name: str
    brand_name: str = ""
    seller_id: int | None = None
    seller_product_id: int | None = None
    price: int | None = None
    original_price: int | None = None
    list_price: int | None = None
    discount: int | None = None
    discount_rate: int | None = None
    rating_average: float | None = None
    review_count: int = 0
    quantity_sold: int = 0
    inventory_status: str = ""
    url_path: str = ""
    snapshot_date: str


class TikiProducts(Adapter):
    name = "tiki_products"
    description = "Tiki Vietnam product listings across 5 major categories (pricing, sold, rating)."
    schema = TikiProduct
    min_delay = 0.4
    respect_robots = False
    headers = TIKI_HEADERS
    max_pages = 100

    def seeds(self) -> list[str]:
        pages_per_cat = int(os.getenv("TIKI_PAGES_PER_CAT", "10"))
        return [
            LISTING_URL.format(cat_id=cid, page=p)
            for cid in CATEGORIES
            for p in range(1, pages_per_cat + 1)
        ]

    def parse(self, raw: RawResponse) -> list[TikiProduct]:
        qs = parse_qs(urlparse(raw.url).query)
        cat_id = int(qs.get("category", ["0"])[0])
        slug, cat_name = CATEGORIES.get(cat_id, ("other", "Other"))
        today = date.today().isoformat()
        payload = raw.json()
        items = payload.get("data") or []
        out: list[TikiProduct] = []
        for it in items:
            if not isinstance(it, dict) or it.get("id") is None:
                continue
            qsold = it.get("quantity_sold")
            sold_val = int(qsold.get("value", 0)) if isinstance(qsold, dict) else 0
            out.append(
                TikiProduct(
                    product_id=int(it["id"]),
                    sku=str(it.get("sku") or ""),
                    name=str(it.get("name") or "").strip(),
                    category_id=cat_id,
                    category_slug=slug,
                    category_name=cat_name,
                    brand_name=str(it.get("brand_name") or "").strip(),
                    seller_id=int(it["seller_id"]) if it.get("seller_id") is not None else None,
                    seller_product_id=(
                        int(it["seller_product_id"])
                        if it.get("seller_product_id") is not None
                        else None
                    ),
                    price=int(it["price"]) if it.get("price") is not None else None,
                    original_price=(
                        int(it["original_price"]) if it.get("original_price") is not None else None
                    ),
                    list_price=int(it["list_price"]) if it.get("list_price") is not None else None,
                    discount=int(it["discount"]) if it.get("discount") is not None else None,
                    discount_rate=(
                        int(it["discount_rate"]) if it.get("discount_rate") is not None else None
                    ),
                    rating_average=(
                        float(it["rating_average"])
                        if it.get("rating_average") is not None
                        else None
                    ),
                    review_count=int(it.get("review_count") or 0),
                    quantity_sold=sold_val,
                    inventory_status=str(it.get("inventory_status") or ""),
                    url_path=str(it.get("url_path") or ""),
                    snapshot_date=today,
                )
            )
        return out

    def key(self, record: TikiProduct) -> str:
        return str(record.product_id)


ADAPTER = TikiProducts
