# Data Quality & Medallion Lineage Report

## 1. Layer Row Counts (Bronze → Silver → SCD2 → Gold)

| Layer | Table | Rows |
|---|---|---:|
| Bronze | `bronze.products` | 1,393 |
| Bronze | `bronze.reviews` | 2,999 |
| Silver | `silver.stg_products` (valid) | 1,393 |
| Silver | `silver.quarantine_products` (dead-letter) | 0 |
| Silver | `silver.stg_reviews` | 2,999 |
| Gold (SCD2) | `gold.dim_product` (total / current) | 1,393 / 1,393 |
| Gold (Dim) | `gold.dim_seller` | 103 |
| Gold (Dim) | `gold.dim_category` | 5 |
| Gold (Dim) | `gold.dim_date` | 2,789 |
| Gold (Fact) | `gold.fct_product_daily` | 1,393 |
| Gold (Fact) | `gold.fct_reviews` | 2,999 |
| Gold (Mart) | `gold.mart_price_anomalies` | 33 |

## 2. Quarantine Breakdown (Contract Violations)

0 contract violations observed in current Bronze partitions.

## 3. Gold Mart — Category Pricing & Cumulative GMV

| Category | Active SKUs | Sellers | Median Price (VND) | Avg Discount | Avg Rating | Units Sold | Est. Cum. GMV (billion VND) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Điện Thoại - Máy Tính Bảng | 114 | 14 | 5,690,000 | 8.2% | 4.90 | 33,640 | 397.8 |
| Nhà Sách Tiki | 320 | 1 | 108,150 | 21.7% | 4.90 | 1,220,326 | 156.9 |
| Nhà Cửa - Đời Sống | 320 | 2 | 298,540 | 44.7% | 4.71 | 322,018 | 129.9 |
| Laptop - Máy Vi Tính - Linh Kiện | 319 | 43 | 420,000 | 11.0% | 4.76 | 114,795 | 111.0 |
| Thiết Bị Số - Phụ Kiện Số | 320 | 26 | 287,000 | 15.2% | 4.77 | 167,825 | 53.8 |

## 4. Historical Review Coverage

- Date range: `2019-04-15` → `2026-12-02`
- Average rating: `4.62 / 5.0`
- Median days from purchase to review: `4.9` days
- Reviews with photos: `58.5%`
