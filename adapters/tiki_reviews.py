"""crawlkit adapter for historical Tiki product reviews (PII-free: no customer IDs/names)."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import duckdb
from crawlkit import Adapter, RawResponse
from pydantic import BaseModel

from tiki_lakehouse.config import DEFAULT_DATA_DIR, TIKI_HEADERS

REVIEW_URL = "https://tiki.vn/api/v2/reviews?limit=20&page={page}&product_id={pid}"
FALLBACK_PIDS = [138481685, 53080935, 247241493]


class TikiReview(BaseModel):
    review_id: int
    product_id: int
    seller_id: int | None = None
    seller_name: str = ""
    rating: int
    title: str = ""
    content: str = ""
    thank_count: int = 0
    comment_count: int = 0
    has_photo: bool = False
    created_at_ts: int | None = None
    purchased_at_ts: int | None = None
    review_date: str = ""


def _top_product_ids(data_dir: Path, top_n: int) -> list[int]:
    bronze_glob = data_dir / "bronze" / "products"
    files = list(bronze_glob.rglob("*.parquet")) if bronze_glob.exists() else []
    if not files:
        ex = data_dir / "export" / "tiki_products.parquet"
        if ex.exists():
            files = [ex]
    if not files:
        return FALLBACK_PIDS
    glob_str = (
        (bronze_glob / "**" / "*.parquet").as_posix()
        if bronze_glob.exists()
        else files[0].as_posix()
    )
    con = duckdb.connect()
    rows = con.execute(f"""
        SELECT product_id
        FROM read_parquet('{glob_str}', hive_partitioning=true)
        WHERE review_count >= 10
        GROUP BY product_id
        ORDER BY MAX(review_count) DESC
        LIMIT {int(top_n)}
    """).fetchall()
    return [int(r[0]) for r in rows] or FALLBACK_PIDS


class TikiReviews(Adapter):
    name = "tiki_reviews"
    description = "Historical Tiki reviews (PII-free, multi-year timestamps & seller names)."
    schema = TikiReview
    min_delay = 0.35
    respect_robots = False
    headers = TIKI_HEADERS
    max_pages = 300

    def seeds(self) -> list[str]:
        top_n = int(os.getenv("TIKI_REVIEW_PRODUCTS", "35"))
        pages_per_prod = int(os.getenv("TIKI_REVIEW_PAGES", "6"))
        pids = _top_product_ids(DEFAULT_DATA_DIR, top_n)
        return [
            REVIEW_URL.format(pid=pid, page=p)
            for pid in pids
            for p in range(1, pages_per_prod + 1)
        ]

    def parse(self, raw: RawResponse) -> list[TikiReview]:
        qs = parse_qs(urlparse(raw.url).query)
        pid = int(qs.get("product_id", ["0"])[0])
        items = raw.json().get("data") or []
        out: list[TikiReview] = []
        for r in items:
            if not isinstance(r, dict) or r.get("id") is None:
                continue
            seller = r.get("seller") if isinstance(r.get("seller"), dict) else {}
            created_by = r.get("created_by") if isinstance(r.get("created_by"), dict) else {}
            c_ts = int(r["created_at"]) if r.get("created_at") else None
            p_ts = int(created_by["purchased_at"]) if created_by.get("purchased_at") else None
            r_date = (
                datetime.fromtimestamp(c_ts, tz=timezone.utc).strftime("%Y-%m-%d") if c_ts else ""
            )
            out.append(
                TikiReview(
                    review_id=int(r["id"]),
                    product_id=int(r.get("product_id") or pid),
                    seller_id=int(seller["id"]) if seller.get("id") is not None else None,
                    seller_name=str(seller.get("name") or "").strip(),
                    rating=int(r.get("rating") or 0),
                    title=str(r.get("title") or "").strip(),
                    content=str(r.get("content") or "").strip(),
                    thank_count=int(r.get("thank_count") or 0),
                    comment_count=int(r.get("comment_count") or 0),
                    has_photo=bool(r.get("is_photo") or r.get("images")),
                    created_at_ts=c_ts,
                    purchased_at_ts=p_ts,
                    review_date=r_date,
                )
            )
        return out

    def key(self, record: TikiReview) -> str:
        return str(record.review_id)


ADAPTER = TikiReviews
