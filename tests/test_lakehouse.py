"""End-to-end dbt Lakehouse tests: Quarantine routing, SCD Type 2 evolution, and Idempotency."""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from tiki_lakehouse.ingest import write_synthetic_bronze
from tiki_lakehouse.transform import run_transform

DBT_DIR = Path(__file__).resolve().parent.parent / "dbt_tiki"


def _sample_products(
    snapshot_date: str, price_p1: int = 100000, ingested: str = "2026-12-01T08:00:00"
):
    return pd.DataFrame([
        # Valid product 1 (price changes on day 2 to test SCD Type 2)
        {
            "product_id": 101, "sku": "SKU101", "name": "Laptop A", "category_id": 1846,
            "category_slug": "laptop_it", "category_name": "Laptop", "brand_name": "Dell",
            "seller_id": 1, "seller_product_id": 1001, "price": price_p1,
            "original_price": 150000, "list_price": 150000, "discount": 150000 - price_p1,
            "discount_rate": round(100 * (150000 - price_p1) / 150000),
            "rating_average": 4.8, "review_count": 20, "quantity_sold": 50,
            "inventory_status": "available", "url_path": "p101.html",
            "snapshot_date": snapshot_date, "_ingested_at": ingested,
        },
        # Valid product 2
        {
            "product_id": 102, "sku": "SKU102", "name": "Sach B", "category_id": 8322,
            "category_slug": "books", "category_name": "Sach", "brand_name": "",
            "seller_id": 22, "seller_product_id": 1002, "price": 80000,
            "original_price": 100000, "list_price": 100000, "discount": 20000,
            "discount_rate": 20, "rating_average": 4.5, "review_count": 10, "quantity_sold": 120,
            "inventory_status": "available", "url_path": "p102.html",
            "snapshot_date": snapshot_date, "_ingested_at": ingested,
        },
        # Contract violation 1: non-positive price -> must route to quarantine_products
        {
            "product_id": 901, "sku": "BAD1", "name": "Broken Zero Price", "category_id": 8322,
            "category_slug": "books", "category_name": "Sach", "brand_name": "X",
            "seller_id": 1, "seller_product_id": 1901, "price": 0,
            "original_price": 50000, "list_price": 50000, "discount": 0,
            "discount_rate": 0, "rating_average": 4.0, "review_count": 1, "quantity_sold": 1,
            "inventory_status": "available", "url_path": "bad1.html",
            "snapshot_date": snapshot_date, "_ingested_at": ingested,
        },
        # Contract violation 2: original_price < price -> must route to quarantine_products
        {
            "product_id": 902, "sku": "BAD2", "name": "Broken Original Price", "category_id": 8322,
            "category_slug": "books", "category_name": "Sach", "brand_name": "X",
            "seller_id": 1, "seller_product_id": 1902, "price": 120000,
            "original_price": 90000, "list_price": 90000, "discount": 0,
            "discount_rate": 0, "rating_average": 4.0, "review_count": 1, "quantity_sold": 1,
            "inventory_status": "available", "url_path": "bad2.html",
            "snapshot_date": snapshot_date, "_ingested_at": ingested,
        },
    ])


def _sample_reviews():
    return pd.DataFrame([
        {
            "review_id": 5001, "product_id": 101, "seller_id": 1, "seller_name": "Tiki Trading",
            "rating": 5, "title": "Tot", "content": "May chay rat em", "thank_count": 3,
            "comment_count": 0, "has_photo": True, "created_at_ts": 1735689600,
            "purchased_at_ts": 1735257600, "review_date": "2025-01-01",
            "_ingested_at": "2026-12-01T08:00:00",
        },
        {
            "review_id": 5002, "product_id": 102, "seller_id": 22, "seller_name": "Nha Sach Alpha",
            "rating": 2, "title": "Giao cham", "content": "Hop bi mop", "thank_count": 0,
            "comment_count": 1, "has_photo": False, "created_at_ts": 1738368000,
            "purchased_at_ts": 1738022400, "review_date": "2025-02-01",
            "_ingested_at": "2026-12-01T08:00:00",
        },
    ])


def test_medallion_quarantine_scd2_and_idempotency(tmp_path):
    data_dir = tmp_path / "data"
    bronze = data_dir / "bronze"

    # Day 1 ingest + dbt build (Silver -> SCD2 Snapshot -> Gold -> dbt test)
    write_synthetic_bronze(
        _sample_products("2026-12-01", price_p1=100000, ingested="2026-12-01T08:00:00"),
        _sample_reviews(),
        bronze,
        "2026-12-01",
    )
    run_transform(data_dir=data_dir, dbt_dir=DBT_DIR, run_tests=True)

    con = duckdb.connect(str(data_dir / "lakehouse.duckdb"), read_only=True)
    assert con.execute("SELECT count(*) FROM main_silver.stg_products").fetchone()[0] == 2
    q_rows = con.execute(
        "SELECT quarantine_reason FROM main_silver.quarantine_products"
    ).fetchall()
    reasons = {r[0] for r in q_rows}
    assert reasons == {"non_positive_price", "original_price_below_sale_price"}
    assert con.execute("SELECT count(*) FROM main_gold.dim_product").fetchone()[0] == 2
    con.close()

    # Re-run Day 1 without changes -> MUST be idempotent (0 new SCD2 versions, 0 duplicate facts)
    run_transform(data_dir=data_dir, dbt_dir=DBT_DIR, run_tests=True)
    con = duckdb.connect(str(data_dir / "lakehouse.duckdb"), read_only=True)
    assert con.execute("SELECT count(*) FROM main_gold.dim_product").fetchone()[0] == 2
    assert con.execute("SELECT count(*) FROM main_gold.fct_product_daily").fetchone()[0] == 2
    con.close()

    # Day 2: product 101 changes price 100,000 -> 125,000 -> SCD Type 2 opens a 2nd version!
    write_synthetic_bronze(
        _sample_products("2026-12-02", price_p1=125000, ingested="2026-12-02T08:00:00"),
        _sample_reviews(),
        bronze,
        "2026-12-02",
    )
    run_transform(data_dir=data_dir, dbt_dir=DBT_DIR, run_tests=True)

    con = duckdb.connect(str(data_dir / "lakehouse.duckdb"), read_only=True)
    p101 = con.execute("""
        SELECT price, is_current
        FROM main_gold.dim_product
        WHERE product_id = 101
        ORDER BY valid_from
    """).fetchall()
    assert p101 == [(100000, False), (125000, True)]
    assert con.execute("SELECT count(*) FROM main_gold.fct_product_daily").fetchone()[0] == 4
    con.close()
