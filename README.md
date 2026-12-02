# E-Commerce-Lakehouse-Viet-Nam

A **medallion data lakehouse** (`Bronze → Silver/Quarantine → SCD Type 2 → Gold Star Schema`) built on Vietnamese e-commerce data. It covers five key Tiki product categories and customer review history from `2019–2026`.

The ingestion layer uses **[crawlkit](https://github.com/phatnguyen196-solverboiz/crawlkit)** to write immutable raw data in daily partitions (`dt=YYYY-MM-DD`). The transformation and data quality layers use **`dbt-duckdb`**.

```mermaid
flowchart LR
  subgraph Bronze["Bronze Layer (crawlkit · Append-Only)"]
    P["tiki_products adapter<br/>5 VN categories"] --> BP["data/bronze/products/dt=...<br/>Parquet ZSTD"]
    R["tiki_reviews adapter<br/>PII-free (2019–2026)"] --> BR["data/bronze/reviews/dt=...<br/>Parquet ZSTD"]
  end
  subgraph Silver["Silver Layer (dbt-duckdb)"]
    BP --> SP["stg_products<br/>dedup · type-cast · contracts"]
    BP --> QP["quarantine_products<br/>dead-letter + reason"]
    BR --> SR["stg_reviews<br/>dedup · days_to_review"]
    SP --> SCD["snap_product_price<br/>dbt Snapshot (SCD Type 2)"]
  end
  subgraph Gold["Gold Layer (Star Schema & Marts)"]
    SCD --> DP["dim_product (SCD2)"]
    SP & SR --> DS["dim_seller · dim_category · dim_date"]
    SP --> FPD["fct_product_daily"]
    SR & DP --> FR["fct_reviews"]
    FPD & FR & DS --> M["mart_category_pricing<br/>mart_seller_scorecard<br/>mart_price_anomalies"]
  end
```

---

## Data model: star schema and data contracts

- **Quarantine / Dead-Letter (`silver.quarantine_products`):** Isolates records that violate data contracts (`non_positive_price`, `original_price_below_sale_price`, `rating_out_of_bounds`, `negative_quantity_sold`) and records the reason instead of silently dropping them or stopping the pipeline.
- **SCD Type 2 (`snapshots.snap_product_price` → `gold.dim_product`):** Tracks daily changes to `price`, `original_price`, `discount_rate`, `rating_average`, `quantity_sold`, and `inventory_status` using `valid_from`, `valid_to`, and `is_current`.
- **Automated validation (`dbt test` + `pytest`):** Checks primary keys (`unique`, `not_null`), star-schema foreign keys (fact-to-dimension `relationships`), price bounds (`assert_valid_price_bounds`), SCD Type 2 invariants (`assert_scd2_single_current_row`), and uniqueness of daily fact keys (`assert_no_duplicate_daily_fact`). An end-to-end test verifies **idempotency** when reprocessing the same daily partition.

---

## Dataset summary and data quality

See [reports/data_quality.md](reports/data_quality.md) for the full report.

### 1. Record counts across the medallion layers

| Layer | Table | Rows |
|---|---|---:|
| Bronze | `bronze.products` | 1,393 |
| Bronze | `bronze.reviews` (PII-free, `2019-04-15` → `2026-12-02`) | 2,999 |
| Silver | `silver.stg_products` (valid) | 1,393 |
| Silver | `silver.quarantine_products` (contract violations) | 0 |
| Silver | `silver.stg_reviews` | 2,999 |
| Gold (SCD2) | `gold.dim_product` (total / current) | 1,393 / 1,393 |
| Gold (Dim) | `gold.dim_seller` / `dim_category` / `dim_date` | 103 / 5 / 2,789 |
| Gold (Fact) | `gold.fct_product_daily` / `fct_reviews` | 1,393 / 2,999 |
| Gold (Mart) | `gold.mart_price_anomalies` (unusually large discounts / ≥65%) | 33 |

### 2. Gold mart: pricing, discounts, and sales by category

| Category | Active SKUs | Sellers | Median price (VND) | Avg. discount | Avg. rating | Units sold | Est. cumulative GMV (billion VND) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Phones and tablets | 114 | 14 | 5,690,000 | 8.2% | 4.90 | 33,640 | 397.8 |
| Tiki bookstore | 320 | 1 | 108,150 | 21.7% | 4.90 | 1,220,326 | 156.9 |
| Home and living | 320 | 2 | 298,540 | 44.7% | 4.71 | 322,018 | 129.9 |
| Laptops, computers, and components | 319 | 43 | 420,000 | 11.0% | 4.76 | 114,795 | 111.0 |
| Digital devices and accessories | 320 | 26 | 287,000 | 15.2% | 4.77 | 167,825 | 53.8 |

![Gold mart metrics by product category](reports/figures/category_marts.png)

### 3. Customer review history (`gold.fct_reviews`, `2019–2026`)

The average rating was **`4.62 / 5.0`**. The median time from purchase to review was **`4.9 days`**, and **`58.5%`** of reviews included images.

![Customer reviews over time](reports/figures/review_history.png)

---

## Storage and analytical-query benchmark (DuckDB)

The benchmark uses an expanded Tiki catalog dataset with 20 days of history (**27,860 rows**) and reports median latency over 15 runs. See [reports/benchmark.md](reports/benchmark.md) for details.

| Storage format | Size (MB) | Compression vs. JSONL | Full aggregate (ms) | Filtered aggregate (ms) | Filtered speedup |
|---|---:|---:|---:|---:|---:|
| Raw JSONL | 9.646 | 1.0x | 102.57 | 98.79 | **1.0x** |
| Parquet (Snappy, 1 file) | 0.286 | 33.7x | 3.05 | 2.80 | **35.3x** |
| Parquet (ZSTD + Hive Partitioned) | 0.118 | **81.5x** | 8.12 | 4.34 | **22.8x** |

**Benchmark takeaway:** ZSTD Parquet partitioned by `category_slug` used **81.5× less storage** than JSONL (`0.118 MB` vs. `9.646 MB`). At roughly 28,000 rows (about 120 KB), a single Snappy file still had lower filtered latency (`2.80 ms` vs. `4.34 ms`) because opening metadata across many partition files adds overhead. Consider Hive partitioning once a table reaches hundreds of megabytes, or combine it with periodic compaction.

![Storage size and query latency benchmark](reports/figures/storage_benchmark.png)

---

## Repository layout

```text
E-Commerce-Lakehouse-Viet-Nam/
├── crawlkit.yaml                   # Configures Bronze ingestion through crawlkit
├── Dockerfile                      # Packages the complete pipeline environment
├── adapters/
│   ├── tiki_products.py            # crawlkit adapter for 5 Tiki product categories
│   └── tiki_reviews.py             # crawlkit adapter for Vietnamese review history without PII
├── dbt_tiki/
│   ├── dbt_project.yml             # Configures medallion schemas (silver / snapshots / gold)
│   ├── profiles.yml                # Configures the DuckDB connection through environment variables
│   ├── snapshots/
│   │   └── snap_product_price.sql  # SCD Type 2 snapshot of price and sales changes
│   ├── models/
│   │   ├── bronze/sources.yml      # Declares Bronze Parquet sources external to DuckDB
│   │   ├── silver/                 # stg_products, quarantine_products, stg_reviews + schema.yml
│   │   └── gold/                   # dim_* (SCD2), fct_*, mart_* + Star Schema FK tests
│   └── tests/                      # Singular SQL contract tests (price bounds, SCD2, dedup)
├── tiki_lakehouse/
│   ├── ingest.py                   # Orchestrates crawlkit to Bronze ZSTD Parquet by dt=YYYY-MM-DD
│   ├── transform.py                # Runs the dbt DAG (Silver -> Snapshot -> Gold -> dbt test)
│   ├── quality.py                  # Reports on data quality, quarantine, and lineage
│   ├── benchmark.py                # Benchmark JSONL vs Snappy vs Partitioned ZSTD Parquet
│   ├── plots.py                    # Generates 3 observability and benchmark figures
│   └── cli.py                      # CLI `tiki-lh`
├── reports/                        # data_quality.md, benchmark.md, JSON và figures/
├── tests/test_lakehouse.py         # End-to-end dbt tests: quarantine, price SCD2, and idempotency
└── .github/workflows/              # CI (ruff + pytest + dbt) and a daily schedule
```
