"""Generate Data Engineering observability & benchmark charts into reports/figures/."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .config import DEFAULT_DATA_DIR, DEFAULT_REPORTS_DIR  # noqa: E402

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "#fafafa",
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "font.size": 10,
})


def _plot_benchmark(bench: dict, out: Path) -> Path:
    layouts = bench["layouts"]
    names = [r["label"].replace(" (", "\n(") for r in layouts]
    sizes = [r["size_mb"] for r in layouts]
    full_ms = [r["full_agg_ms"] for r in layouts]
    filt_ms = [r["filtered_agg_ms"] for r in layouts]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))
    cols = ["#94a3b8", "#60a5fa", "#1d4ed8"]
    bars = ax1.bar(names, sizes, color=cols, width=0.55)
    for b, r in zip(bars, layouts, strict=True):
        ax1.text(
            b.get_x() + b.get_width() / 2,
            b.get_height() + max(sizes) * 0.02,
            f"{r['size_mb']:.2f} MB\n({r['compression_ratio']:.1f}x)",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )
    ax1.set_ylabel("Storage Size (MB)")
    ax1.set_ylim(0, max(sizes) * 1.25)
    ax1.set_title(f"Storage Footprint ({bench['rows_benchmarked']:,} rows)")

    x = np.arange(len(names))
    w = 0.34
    ax2.bar(x - w / 2, full_ms, width=w, color="#93c5fd", label="Full Aggregation")
    ax2.bar(x + w / 2, filt_ms, width=w, color="#1d4ed8", label="Partition-Filtered Agg")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names)
    ax2.set_ylabel("Median Query Latency (ms)")
    ax2.set_title("DuckDB Analytical Query Latency (Lower is Better)")
    ax2.legend(frameon=False, fontsize=8.5)

    p = out / "storage_benchmark.png"
    fig.tight_layout()
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p


def _plot_category_marts(quality: dict, out: Path) -> Path:
    marts = quality["category_marts"]
    names = [m["category_name"] for m in marts]
    gmv = [m["est_cumulative_gmv_billion_vnd"] for m in marts]
    disc = [m["avg_discount_pct"] for m in marts]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.0, 4.4))
    y = np.arange(len(names))
    ax1.barh(y, gmv[::-1], color="#1d4ed8")
    ax1.set_yticks(y)
    ax1.set_yticklabels(names[::-1], fontsize=9)
    ax1.set_xlabel("Est. Cumulative GMV (billion VND)")
    ax1.set_title("Gold Mart: Cumulative GMV by Category")

    ax2.barh(y, disc[::-1], color="#0d9488")
    ax2.set_yticks(y)
    ax2.set_yticklabels(names[::-1], fontsize=9)
    ax2.set_xlabel("Average Discount (%)")
    ax2.set_title("Gold Mart: Average Discount Depth by Category")

    p = out / "category_marts.png"
    fig.tight_layout()
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p


def _plot_review_history(data_dir: Path, out: Path) -> Path | None:
    db_path = data_dir / "lakehouse.duckdb"
    if not db_path.exists():
        return None
    con = duckdb.connect(str(db_path), read_only=True)
    monthly = con.execute("""
        SELECT d.year_month, count(*) AS reviews, round(avg(f.rating), 2) AS avg_rating
        FROM main_gold.fct_reviews f
        JOIN main_gold.dim_date d ON f.review_date = d.date_day
        WHERE d.year >= 2021
        GROUP BY 1
        ORDER BY 1
    """).df()
    ratings = con.execute("""
        SELECT rating, count(*) AS n
        FROM main_gold.fct_reviews
        GROUP BY 1 ORDER BY 1
    """).df()
    con.close()
    if len(monthly) < 3:
        return None

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.0, 4.4))
    ax1.bar(monthly["year_month"], monthly["reviews"], color="#2563eb", alpha=0.85)
    step = max(1, len(monthly) // 8)
    ax1.set_xticks(range(0, len(monthly), step))
    ax1.set_xticklabels(monthly["year_month"].iloc[::step], rotation=35, ha="right", fontsize=8)
    ax1.set_ylabel("Observed Reviews / Month")
    ax1.set_title("Gold Fact (`fct_reviews`): Multi-Year Review Volume")

    r_cols = ["#dc2626", "#f97316", "#f59e0b", "#60a5fa", "#16a34a"]
    ax2.bar([f"{int(r)}★" for r in ratings["rating"]], ratings["n"], color=r_cols[: len(ratings)])
    ax2.set_ylabel("Review Count")
    ax2.set_title("Rating Distribution Across Sampled Products")

    p = out / "review_history.png"
    fig.tight_layout()
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p


def generate_all_plots(
    data_dir: Path = DEFAULT_DATA_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
) -> list[Path]:
    reports_dir = Path(reports_dir)
    fig_dir = reports_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    quality = json.loads((reports_dir / "data_quality.json").read_text("utf-8"))
    bench = json.loads((reports_dir / "benchmark.json").read_text("utf-8"))

    paths = [
        _plot_benchmark(bench, fig_dir),
        _plot_category_marts(quality, fig_dir),
    ]
    rv = _plot_review_history(Path(data_dir), fig_dir)
    if rv:
        paths.append(rv)
    return paths
