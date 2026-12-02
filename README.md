# E-Commerce-Lakehouse-Viet-Nam

Kiến trúc **Medallion Data Lakehouse** (`Bronze → Silver/Quarantine → SCD Type 2 → Gold Star Schema`) trên dữ liệu thương mại điện tử Việt Nam (Tiki: 5 ngành hàng trọng điểm và lịch sử đánh giá khách hàng giai đoạn `2019–2026`).

Tầng thu thập dữ liệu dùng **[crawlkit](https://github.com/phatnguyen196-solverboiz/crawlkit)** ghi dữ liệu thô bất biến theo phân vùng ngày (`dt=YYYY-MM-DD`), tầng biến đổi và kiểm định chất lượng dữ liệu triển khai bằng **`dbt-duckdb`**.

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

## Mô hình dữ liệu (Star Schema & Data Contracts)

- **Quarantine / Dead-Letter (`silver.quarantine_products`):** Tách riêng bản ghi vi phạm hợp đồng dữ liệu (`non_positive_price`, `original_price_below_sale_price`, `rating_out_of_bounds`, `negative_quantity_sold`) kèm lý do thay vì âm thầm loại bỏ hoặc làm dừng pipeline.
- **SCD Type 2 (`snapshots.snap_product_price` → `gold.dim_product`):** Theo dõi lịch sử thay đổi `price`, `original_price`, `discount_rate`, `rating_average`, `quantity_sold` và `inventory_status` qua từng ngày với cặp cột `valid_from`, `valid_to`, `is_current`.
- **Kiểm định tự động (`dbt test` + `pytest`):** Kiểm tra khóa chính (`unique`, `not_null`), khóa ngoại Star Schema (`relationships` từ Fact → Dim), ràng buộc biên giá (`assert_valid_price_bounds`), bất biến SCD Type 2 (`assert_scd2_single_current_row`), không trùng khóa ngày (`assert_no_duplicate_daily_fact`), cùng test end-to-end xác minh tính **idempotent** khi chạy lặp lại cùng phân vùng ngày.

---

## Thống kê dữ liệu & Data Quality

Báo cáo đầy đủ xem tại [reports/data_quality.md](reports/data_quality.md).

### 1. Số lượng bản ghi qua các tầng Medallion

| Tầng | Bảng | Số dòng |
|---|---|---:|
| Bronze | `bronze.products` | 1,393 |
| Bronze | `bronze.reviews` (PII-free, `2019-04-15` → `2026-12-02`) | 2,999 |
| Silver | `silver.stg_products` (hợp lệ) | 1,393 |
| Silver | `silver.quarantine_products` (vi phạm hợp đồng) | 0 |
| Silver | `silver.stg_reviews` | 2,999 |
| Gold (SCD2) | `gold.dim_product` (tổng / hiện hành) | 1,393 / 1,393 |
| Gold (Dim) | `gold.dim_seller` / `dim_category` / `dim_date` | 103 / 5 / 2,789 |
| Gold (Fact) | `gold.fct_product_daily` / `fct_reviews` | 1,393 / 2,999 |
| Gold (Mart) | `gold.mart_price_anomalies` (giảm giá bất thường / ≥65%) | 33 |

### 2. Gold Mart — Cơ cấu giá, mức giảm và doanh số theo ngành hàng

| Ngành hàng | Active SKUs | Nhà bán | Giá trung vị (VNĐ) | Giảm giá TB | Điểm TB | Đã bán | GMV tích lũy ước tính (Tỷ VNĐ) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Điện Thoại - Máy Tính Bảng | 114 | 14 | 5,690,000 | 8.2% | 4.90 | 33,640 | 397.8 |
| Nhà Sách Tiki | 320 | 1 | 108,150 | 21.7% | 4.90 | 1,220,326 | 156.9 |
| Nhà Cửa - Đời Sống | 320 | 2 | 298,540 | 44.7% | 4.71 | 322,018 | 129.9 |
| Laptop - Máy Vi Tính - Linh Kiện | 319 | 43 | 420,000 | 11.0% | 4.76 | 114,795 | 111.0 |
| Thiết Bị Số - Phụ Kiện Số | 320 | 26 | 287,000 | 15.2% | 4.77 | 167,825 | 53.8 |

![Gold Mart ngành hàng](reports/figures/category_marts.png)

### 3. Lịch sử đánh giá khách hàng (`gold.fct_reviews`, `2019–2026`)

Điểm đánh giá trung bình đạt **`4.62 / 5.0`**, trung vị thời gian từ lúc mua đến lúc đánh giá là **`4.9 ngày`**, tỷ lệ đánh giá kèm hình ảnh đạt **`58.5%`**.

![Lịch sử review theo thời gian](reports/figures/review_history.png)

---

## Benchmark lưu trữ & truy vấn phân tích (DuckDB)

Đo trên tập mở rộng 20 ngày lịch sử danh mục Tiki (**27,860 dòng**), lấy trung vị độ trễ sau 15 lần thực thi (chi tiết tại [reports/benchmark.md](reports/benchmark.md)):

| Định dạng lưu trữ | Dung lượng (MB) | Tỷ lệ nén vs JSONL | Full Agg (ms) | Filtered Agg (ms) | Tăng tốc Filtered |
|---|---:|---:|---:|---:|---:|
| Raw JSONL | 9.646 | 1.0x | 102.57 | 98.79 | **1.0x** |
| Parquet (Snappy, 1 file) | 0.286 | 33.7x | 3.05 | 2.80 | **35.3x** |
| Parquet (ZSTD + Hive Partitioned) | 0.118 | **81.5x** | 8.12 | 4.34 | **22.8x** |

**Nhận xét kỹ thuật:** Parquet ZSTD phân vùng theo `category_slug` giảm dung lượng tới **81.5 lần** so với JSONL (`0.118 MB` vs `9.646 MB`). Tuy nhiên ở quy mô ~28 nghìn dòng (~120 KB), file đơn Snappy vẫn có độ trễ thấp hơn (`2.80 ms` vs `4.34 ms`) do chi phí mở nhiều tệp metadata phân vùng (*small-file overhead*) — vì vậy phân vùng Hive chỉ nên áp dụng khi kích thước bảng đạt ngưỡng hàng trăm MB trở lên hoặc kết hợp compaction định kỳ.

![Benchmark dung lượng và độ trễ truy vấn](reports/figures/storage_benchmark.png)

---

## Cấu trúc thư mục

```text
E-Commerce-Lakehouse-Viet-Nam/
├── crawlkit.yaml                   # Cấu hình thu thập Bronze qua crawlkit
├── Dockerfile                      # Đóng gói môi trường chạy pipeline end-to-end
├── adapters/
│   ├── tiki_products.py            # Adapter crawlkit: 5 ngành hàng Tiki
│   └── tiki_reviews.py             # Adapter crawlkit: lịch sử review tiếng Việt (không PII)
├── dbt_tiki/
│   ├── dbt_project.yml             # Cấu hình Medallion schemas (silver / snapshots / gold)
│   ├── profiles.yml                # Kết nối DuckDB linh hoạt qua biến môi trường
│   ├── snapshots/
│   │   └── snap_product_price.sql  # SCD Type 2 snapshot theo dõi biến động giá & doanh số
│   ├── models/
│   │   ├── bronze/sources.yml      # Khai báo nguồn Parquet Bronze ngoài DuckDB
│   │   ├── silver/                 # stg_products, quarantine_products, stg_reviews + schema.yml
│   │   └── gold/                   # dim_* (SCD2), fct_*, mart_* + Star Schema FK tests
│   └── tests/                      # Singular SQL contract tests (price bounds, SCD2, dedup)
├── tiki_lakehouse/
│   ├── ingest.py                   # Điều phối crawlkit -> Bronze Parquet ZSTD theo dt=YYYY-MM-DD
│   ├── transform.py                # Chạy DAG dbt (Silver -> Snapshot -> Gold -> dbt test)
│   ├── quality.py                  # Báo cáo Data Quality, Quarantine & Lineage
│   ├── benchmark.py                # Benchmark JSONL vs Snappy vs Partitioned ZSTD Parquet
│   ├── plots.py                    # Xuất 3 biểu đồ observability & benchmark
│   └── cli.py                      # CLI `tiki-lh`
├── reports/                        # data_quality.md, benchmark.md, JSON và figures/
├── tests/test_lakehouse.py         # Test end-to-end dbt: Quarantine, SCD2 đổi giá & Idempotency
└── .github/workflows/              # CI (ruff + pytest + dbt) & cron chạy hằng ngày
```
