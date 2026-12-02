"""Storage layout & DuckDB query benchmark: JSONL vs Snappy Parquet vs Partitioned ZSTD."""
from __future__ import annotations

import json
import shutil
import statistics
import time
from pathlib import Path
from typing import Any

import duckdb

from .config import DEFAULT_DATA_DIR, DEFAULT_REPORTS_DIR


def _dir_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def _time_query(con: duckdb.DuckDBPyConnection, sql: str, repeats: int = 15) -> float:
    con.execute(sql).fetchall()  # warm-up
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        con.execute(sql).fetchall()
        times.append((time.perf_counter() - t0) * 1000.0)
    return round(float(statistics.median(times)), 2)


def run_benchmark(
    data_dir: Path = DEFAULT_DATA_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    scale_factor: int = 20,
) -> dict[str, Any]:
    """Benchmark 3 storage formats on real Tiki reviews + products (scaled cleanly for I/O signal)."""
    data_dir = Path(data_dir).resolve()
    db_path = data_dir / "lakehouse.duckdb"
    bench_dir = data_dir / "_bench"
    if bench_dir.exists():
        shutil.rmtree(bench_dir)
    bench_dir.mkdir(parents=True)

    con = duckdb.connect()
    con.execute(f"ATTACH '{db_path.as_posix()}' AS lh (READ_ONLY)")
    # Replicate real Silver products across `scale_factor` synthetic snapshot days to emulate
    # a 20-day production lakehouse footprint (~35k–45k rows) for meaningful storage/scan comparison
    con.execute(f"""
        CREATE TABLE bench_data AS
        SELECT
            p.product_id,
            p.product_name,
            p.category_slug,
            p.brand_name,
            p.seller_id,
            p.price,
            p.original_price,
            p.computed_discount_pct,
            p.rating_average,
            p.quantity_sold,
            p.est_cumulative_gmv_vnd,
            (p.snapshot_date - (g.day_offset * INTERVAL 1 DAY))::DATE AS snapshot_date
        FROM lh.main_silver.stg_products p
        CROSS JOIN generate_series(0, {scale_factor - 1}) g(day_offset)
    """)
    total_rows = int(con.execute("SELECT count(*) FROM bench_data").fetchone()[0])

    jsonl_path = bench_dir / "products.jsonl"
    snappy_path = bench_dir / "products_snappy.parquet"
    zstd_part_dir = bench_dir / "products_zstd_part"

    con.execute(f"COPY bench_data TO '{jsonl_path.as_posix()}' (FORMAT json)")
    con.execute(
        f"COPY bench_data TO '{snappy_path.as_posix()}' (FORMAT parquet, COMPRESSION snappy)"
    )
    con.execute(
        f"COPY bench_data TO '{zstd_part_dir.as_posix()}' "
        "(FORMAT parquet, COMPRESSION zstd, PARTITION_BY (category_slug))"
    )

    q_full_tpl = (
        "SELECT category_slug, count(*), round(avg(price)), sum(quantity_sold) "
        "FROM {src} GROUP BY 1"
    )
    q_filt_tpl = (
        "SELECT seller_id, count(*), round(avg(computed_discount_pct), 2) "
        "FROM {src} WHERE category_slug = 'laptop_it' AND price > 1000000 GROUP BY 1"
    )

    layouts = {
        "raw_jsonl": {
            "label": "Raw JSONL",
            "src": f"read_json_auto('{jsonl_path.as_posix()}', format='newline_delimited')",
            "bytes": _dir_bytes(jsonl_path),
        },
        "parquet_snappy": {
            "label": "Parquet (Snappy, 1 file)",
            "src": f"read_parquet('{snappy_path.as_posix()}')",
            "bytes": _dir_bytes(snappy_path),
        },
        "parquet_zstd_partitioned": {
            "label": "Parquet (ZSTD + Hive Partitioned)",
            "src": f"read_parquet('{(zstd_part_dir / '**' / '*.parquet').as_posix()}', hive_partitioning=true)",
            "bytes": _dir_bytes(zstd_part_dir),
        },
    }

    results: list[dict[str, Any]] = []
    base_bytes = layouts["raw_jsonl"]["bytes"] or 1
    base_filt_ms = 0.0
    for key, cfg in layouts.items():
        full_ms = _time_query(con, q_full_tpl.format(src=cfg["src"]))
        filt_ms = _time_query(con, q_filt_tpl.format(src=cfg["src"]))
        if key == "raw_jsonl":
            base_filt_ms = filt_ms
        results.append({
            "layout": key,
            "label": cfg["label"],
            "size_mb": round(cfg["bytes"] / (1024 * 1024), 3),
            "compression_ratio": round(base_bytes / max(cfg["bytes"], 1), 2),
            "full_agg_ms": full_ms,
            "filtered_agg_ms": filt_ms,
            "filtered_speedup_x": round(base_filt_ms / max(filt_ms, 0.01), 1),
        })

    con.close()
    shutil.rmtree(bench_dir, ignore_errors=True)

    payload = {"rows_benchmarked": total_rows, "scale_days": scale_factor, "layouts": results}
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "benchmark.json").write_text(json.dumps(payload, indent=2), "utf-8")
    (reports_dir / "benchmark.md").write_text(_render_bench_md(payload), "utf-8")
    return payload


def _render_bench_md(b: dict[str, Any]) -> str:
    lines = [
        "# Storage & Query Performance Benchmark",
        "",
        f"Dataset: **{b['rows_benchmarked']:,} rows** ({b['scale_days']}-day simulated Tiki catalog history), "
        "median latency across 15 DuckDB executions.",
        "",
        "| Storage Layout | Size (MB) | Compression vs JSONL | Full Agg (ms) | Filtered Agg (ms) | Filtered Speedup |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in b["layouts"]:
        lines.append(
            f"| {r['label']} | {r['size_mb']:.3f} | {r['compression_ratio']:.1f}x | "
            f"{r['full_agg_ms']:.2f} | {r['filtered_agg_ms']:.2f} | **{r['filtered_speedup_x']:.1f}x** |"
        )
    return "\n".join(lines) + "\n"
