# Storage & Query Performance Benchmark

Dataset: **27,860 rows** (20-day simulated Tiki catalog history), median latency across 15 DuckDB executions.

| Storage Layout | Size (MB) | Compression vs JSONL | Full Agg (ms) | Filtered Agg (ms) | Filtered Speedup |
|---|---:|---:|---:|---:|---:|
| Raw JSONL | 9.646 | 1.0x | 102.57 | 98.79 | **1.0x** |
| Parquet (Snappy, 1 file) | 0.286 | 33.7x | 3.05 | 2.80 | **35.3x** |
| Parquet (ZSTD + Hive Partitioned) | 0.118 | 81.5x | 8.12 | 4.34 | **22.8x** |
