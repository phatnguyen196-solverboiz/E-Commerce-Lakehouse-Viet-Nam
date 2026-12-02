"""Data quality observability, quarantine auditing, SCD2 & Star Schema summaries."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

from .config import DEFAULT_DATA_DIR, DEFAULT_REPORTS_DIR


def run_quality_report(
    data_dir: Path = DEFAULT_DATA_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
) -> dict[str, Any]:
    data_dir = Path(data_dir).resolve()
    db_path = data_dir / "lakehouse.duckdb"
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB lakehouse not found: {db_path}. Run `tiki-lh transform`.")

    con = duckdb.connect(str(db_path), read_only=True)
    prod_glob = (data_dir / "bronze" / "products" / "**" / "*.parquet").as_posix()
    rev_glob = (data_dir / "bronze" / "reviews" / "**" / "*.parquet").as_posix()

    bronze_prods = con.execute(f"SELECT count(*) FROM read_parquet('{prod_glob}')").fetchone()[0]
    bronze_revs = con.execute(f"SELECT count(*) FROM read_parquet('{rev_glob}')").fetchone()[0]

    counts = {
        "bronze_products": int(bronze_prods),
        "bronze_reviews": int(bronze_revs),
        "silver_stg_products": int(con.execute("SELECT count(*) FROM main_silver.stg_products").fetchone()[0]),
        "silver_quarantine_products": int(
            con.execute("SELECT count(*) FROM main_silver.quarantine_products").fetchone()[0]
        ),
        "silver_stg_reviews": int(con.execute("SELECT count(*) FROM main_silver.stg_reviews").fetchone()[0]),
        "scd2_dim_product_total": int(con.execute("SELECT count(*) FROM main_gold.dim_product").fetchone()[0]),
        "scd2_dim_product_current": int(
            con.execute("SELECT count(*) FROM main_gold.dim_product WHERE is_current").fetchone()[0]
        ),
        "gold_dim_seller": int(con.execute("SELECT count(*) FROM main_gold.dim_seller").fetchone()[0]),
        "gold_dim_category": int(con.execute("SELECT count(*) FROM main_gold.dim_category").fetchone()[0]),
        "gold_dim_date": int(con.execute("SELECT count(*) FROM main_gold.dim_date").fetchone()[0]),
        "gold_fct_product_daily": int(
            con.execute("SELECT count(*) FROM main_gold.fct_product_daily").fetchone()[0]
        ),
        "gold_fct_reviews": int(con.execute("SELECT count(*) FROM main_gold.fct_reviews").fetchone()[0]),
        "gold_price_anomalies": int(
            con.execute("SELECT count(*) FROM main_gold.mart_price_anomalies").fetchone()[0]
        ),
    }

    quarantine_breakdown = [
        {"reason": r[0], "rows": int(r[1])}
        for r in con.execute("""
            SELECT quarantine_reason, count(*)
            FROM main_silver.quarantine_products
            GROUP BY 1 ORDER BY 2 DESC
        """).fetchall()
    ]

    cat_summary = con.execute("""
        SELECT category_name, active_skus, active_sellers, median_price_vnd,
               avg_discount_pct, avg_rating, total_units_sold, est_cumulative_gmv_billion_vnd
        FROM main_gold.mart_category_pricing
    """).df().to_dict(orient="records")

    top_sellers = con.execute("""
        SELECT seller_name, catalog_skus, total_units_sold, avg_catalog_rating,
               reviews_sampled, negative_review_pct, median_days_to_review
        FROM main_gold.mart_seller_scorecard
        ORDER BY total_units_sold DESC
        LIMIT 8
    """).df().to_dict(orient="records")

    rev_span = con.execute("""
        SELECT min(review_date)::varchar, max(review_date)::varchar,
               round(avg(rating), 2), round(median(days_to_review), 1),
               round(100.0 * avg(case when has_photo then 1.0 else 0.0 end), 1)
        FROM main_gold.fct_reviews
    """).fetchone()

    review_profile = {
        "min_date": rev_span[0],
        "max_date": rev_span[1],
        "avg_rating": float(rev_span[2] or 0.0),
        "median_days_to_review": float(rev_span[3] or 0.0),
        "photo_review_pct": float(rev_span[4] or 0.0),
    }

    con.close()

    report = {
        "layer_counts": counts,
        "quarantine_breakdown": quarantine_breakdown,
        "category_marts": cat_summary,
        "top_sellers": top_sellers,
        "review_profile": review_profile,
    }

    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "data_quality.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), "utf-8"
    )
    (reports_dir / "data_quality.md").write_text(_render_quality_md(report), "utf-8")
    return report


def _render_quality_md(rep: dict[str, Any]) -> str:
    c = rep["layer_counts"]
    rp = rep["review_profile"]
    lines = [
        "# Data Quality & Medallion Lineage Report",
        "",
        "## 1. Layer Row Counts (Bronze → Silver → SCD2 → Gold)",
        "",
        "| Layer | Table | Rows |",
        "|---|---|---:|",
        f"| Bronze | `bronze.products` | {c['bronze_products']:,} |",
        f"| Bronze | `bronze.reviews` | {c['bronze_reviews']:,} |",
        f"| Silver | `silver.stg_products` (valid) | {c['silver_stg_products']:,} |",
        f"| Silver | `silver.quarantine_products` (dead-letter) | {c['silver_quarantine_products']:,} |",
        f"| Silver | `silver.stg_reviews` | {c['silver_stg_reviews']:,} |",
        f"| Gold (SCD2) | `gold.dim_product` (total / current) | {c['scd2_dim_product_total']:,} / {c['scd2_dim_product_current']:,} |",
        f"| Gold (Dim) | `gold.dim_seller` | {c['gold_dim_seller']:,} |",
        f"| Gold (Dim) | `gold.dim_category` | {c['gold_dim_category']:,} |",
        f"| Gold (Dim) | `gold.dim_date` | {c['gold_dim_date']:,} |",
        f"| Gold (Fact) | `gold.fct_product_daily` | {c['gold_fct_product_daily']:,} |",
        f"| Gold (Fact) | `gold.fct_reviews` | {c['gold_fct_reviews']:,} |",
        f"| Gold (Mart) | `gold.mart_price_anomalies` | {c['gold_price_anomalies']:,} |",
        "",
        "## 2. Quarantine Breakdown (Contract Violations)",
        "",
    ]
    if rep["quarantine_breakdown"]:
        lines += ["| Reason | Rows |", "|---|---:|"]
        for q in rep["quarantine_breakdown"]:
            lines.append(f"| `{q['reason']}` | {q['rows']:,} |")
    else:
        lines.append("0 contract violations observed in current Bronze partitions.")

    lines += [
        "",
        "## 3. Gold Mart — Category Pricing & Cumulative GMV",
        "",
        "| Category | Active SKUs | Sellers | Median Price (VND) | Avg Discount | Avg Rating | Units Sold | Est. Cum. GMV (billion VND) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in rep["category_marts"]:
        lines.append(
            f"| {m['category_name']} | {int(m['active_skus']):,} | {int(m['active_sellers']):,} | "
            f"{int(m['median_price_vnd']):,} | {m['avg_discount_pct']:.1f}% | "
            f"{m['avg_rating'] or 0:.2f} | {int(m['total_units_sold']):,} | "
            f"{m['est_cumulative_gmv_billion_vnd']:,.1f} |"
        )

    lines += [
        "",
        "## 4. Historical Review Coverage",
        "",
        f"- Date range: `{rp['min_date']}` → `{rp['max_date']}`",
        f"- Average rating: `{rp['avg_rating']:.2f} / 5.0`",
        f"- Median days from purchase to review: `{rp['median_days_to_review']:.1f}` days",
        f"- Reviews with photos: `{rp['photo_review_pct']:.1f}%`",
    ]
    return "\n".join(lines) + "\n"
