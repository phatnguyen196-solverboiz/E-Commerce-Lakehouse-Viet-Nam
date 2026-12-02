"""Bronze ingestion orchestrator: runs crawlkit adapters & writes partitioned Bronze Parquet."""
from __future__ import annotations

import logging
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from crawlkit import load_adapter
from crawlkit import run as crawl_run
from crawlkit.core.analytics import export as crawl_export

from .config import DEFAULT_DATA_DIR

log = logging.getLogger("tiki_lh.ingest")


def _write_bronze_partition(
    source_parquet: Path,
    bronze_dir: Path,
    table_name: str,
    partition_dt: str,
) -> int:
    """Write an immutable, ZSTD-compressed daily Bronze Parquet partition with `_ingested_at`."""
    con = duckdb.connect()
    ingested_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out_dir = bronze_dir / table_name / f"dt={partition_dt}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "part.parquet"
    df = con.execute(f"SELECT * FROM read_parquet('{source_parquet.as_posix()}')").df()
    df["_ingested_at"] = ingested_at
    con.register("_bronze_df", df)
    con.execute(f"COPY _bronze_df TO '{out_file.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    return int(len(df))


def ingest_bronze(
    data_dir: Path = DEFAULT_DATA_DIR,
    pages_per_cat: int = 10,
    review_products: int = 35,
    review_pages: int = 6,
    keep_raw: bool = True,
) -> dict[str, Any]:
    """Run crawlkit product & review adapters sequentially and materialize Bronze Parquet."""
    data_dir = Path(data_dir).resolve()
    bronze_dir = data_dir / "bronze"
    today = date.today().isoformat()

    os.environ["TIKI_PAGES_PER_CAT"] = str(pages_per_cat)
    os.environ["TIKI_REVIEW_PRODUCTS"] = str(review_products)
    os.environ["TIKI_REVIEW_PAGES"] = str(review_pages)

    # 1. Products catalog first (so review adapter can discover top-reviewed SKUs)
    prod_adapter = load_adapter("tiki_products")
    prod_res = crawl_run(
        prod_adapter,
        data_dir=str(data_dir),
        max_pages=pages_per_cat * 5 + 5,
        keep_raw=keep_raw,
        alert=False,
    )
    crawl_export(data_dir)
    prod_rows = _write_bronze_partition(
        data_dir / "export" / "tiki_products.parquet", bronze_dir, "products", today
    )
    log.info("Bronze products [%s]: %d rows (crawl ok=%s)", today, prod_rows, prod_res.ok)

    # 2. Historical Vietnamese reviews for top-reviewed products
    rev_adapter = load_adapter("tiki_reviews")
    rev_res = crawl_run(
        rev_adapter,
        data_dir=str(data_dir),
        max_pages=review_products * review_pages + 10,
        keep_raw=keep_raw,
        alert=False,
    )
    crawl_export(data_dir)
    rev_rows = _write_bronze_partition(
        data_dir / "export" / "tiki_reviews.parquet", bronze_dir, "reviews", today
    )
    log.info("Bronze reviews [%s]: %d rows (crawl ok=%s)", today, rev_rows, rev_res.ok)

    return {
        "partition_dt": today,
        "products": {"rows": prod_rows, "crawl_stats": dict(prod_res.stats)},
        "reviews": {"rows": rev_rows, "crawl_stats": dict(rev_res.stats)},
    }


def write_synthetic_bronze(
    products_df: pd.DataFrame,
    reviews_df: pd.DataFrame,
    bronze_dir: Path,
    partition_dt: str,
) -> None:
    """Helper used by tests to write Bronze partitions cleanly."""
    con = duckdb.connect()
    for name, df in (("products", products_df), ("reviews", reviews_df)):
        p = bronze_dir / name / f"dt={partition_dt}" / "part.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        con.register("_tmp", df)
        con.execute(f"COPY _tmp TO '{p.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
