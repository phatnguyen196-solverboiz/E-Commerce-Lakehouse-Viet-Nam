"""CLI orchestrator (`tiki-lh ingest | transform | quality | benchmark | plots | run-all`)."""
from __future__ import annotations

import logging
from pathlib import Path

import typer

from . import __version__
from .config import DEFAULT_DATA_DIR, DEFAULT_DBT_DIR, DEFAULT_REPORTS_DIR

app = typer.Typer(
    help="Vietnam E-Commerce Medallion Lakehouse (Tiki + crawlkit + dbt-duckdb).",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode=None,
)


def _setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    if not verbose:
        logging.getLogger("httpx").setLevel(logging.WARNING)


@app.command("version")
def version_cmd() -> None:
    typer.echo(f"tiki-lakehouse {__version__}")


@app.command("ingest")
def ingest_cmd(
    data_dir: Path = typer.Option(DEFAULT_DATA_DIR, "--data-dir", "-d"),
    pages_per_cat: int = typer.Option(10, help="Listing pages per category (40 SKUs/page)."),
    review_products: int = typer.Option(35, help="Top-reviewed products to collect reviews for."),
    review_pages: int = typer.Option(6, help="Review pages per product (20 reviews/page)."),
    verbose: bool = typer.Option(False, "-v"),
) -> None:
    """Ingest live Tiki catalog & historical reviews into partitioned Bronze Parquet."""
    from .ingest import ingest_bronze

    _setup_logging(verbose)
    res = ingest_bronze(
        data_dir=data_dir,
        pages_per_cat=pages_per_cat,
        review_products=review_products,
        review_pages=review_pages,
    )
    typer.echo(
        f"Bronze [{res['partition_dt']}]: products={res['products']['rows']:,}  "
        f"reviews={res['reviews']['rows']:,}"
    )


@app.command("transform")
def transform_cmd(
    data_dir: Path = typer.Option(DEFAULT_DATA_DIR, "--data-dir", "-d"),
    dbt_dir: Path = typer.Option(DEFAULT_DBT_DIR, "--dbt-dir"),
    no_tests: bool = typer.Option(False, "--no-tests"),
) -> None:
    """Run dbt Medallion DAG: Silver -> SCD2 Snapshot -> Gold Star Schema -> dbt test."""
    from .transform import run_transform

    run_transform(data_dir=data_dir, dbt_dir=dbt_dir, run_tests=not no_tests)
    typer.echo("dbt Silver -> SCD2 Snapshot -> Gold -> Tests: OK")


@app.command("quality")
def quality_cmd(
    data_dir: Path = typer.Option(DEFAULT_DATA_DIR, "--data-dir", "-d"),
    reports_dir: Path = typer.Option(DEFAULT_REPORTS_DIR, "--reports-dir", "-r"),
) -> None:
    """Generate Data Quality & Medallion Lineage report."""
    from .quality import run_quality_report

    rep = run_quality_report(data_dir=data_dir, reports_dir=reports_dir)
    c = rep["layer_counts"]
    typer.echo(
        f"Valid SKUs={c['silver_stg_products']:,}  "
        f"Quarantined={c['silver_quarantine_products']:,}  "
        f"Reviews={c['gold_fct_reviews']:,}  Sellers={c['gold_dim_seller']:,}  "
        f"Anomalies={c['gold_price_anomalies']:,}"
    )


@app.command("benchmark")
def benchmark_cmd(
    data_dir: Path = typer.Option(DEFAULT_DATA_DIR, "--data-dir", "-d"),
    reports_dir: Path = typer.Option(DEFAULT_REPORTS_DIR, "--reports-dir", "-r"),
    scale: int = typer.Option(20, help="Simulated days multiplier for benchmark."),
) -> None:
    """Benchmark JSONL vs Snappy Parquet vs Hive-Partitioned ZSTD Parquet."""
    from .benchmark import run_benchmark

    b = run_benchmark(data_dir=data_dir, reports_dir=reports_dir, scale_factor=scale)
    for r in b["layouts"]:
        typer.echo(
            f"{r['label']:<34} {r['size_mb']:6.3f} MB ({r['compression_ratio']:4.1f}x)  "
            f"filt={r['filtered_agg_ms']:5.2f} ms ({r['filtered_speedup_x']:4.1f}x)"
        )


@app.command("plots")
def plots_cmd(
    data_dir: Path = typer.Option(DEFAULT_DATA_DIR, "--data-dir", "-d"),
    reports_dir: Path = typer.Option(DEFAULT_REPORTS_DIR, "--reports-dir", "-r"),
) -> None:
    """Generate observability & benchmark charts into reports/figures/."""
    from .plots import generate_all_plots

    for p in generate_all_plots(data_dir=data_dir, reports_dir=reports_dir):
        typer.echo(f"figure -> {p}")


@app.command("run-all")
def run_all_cmd(
    data_dir: Path = typer.Option(DEFAULT_DATA_DIR, "--data-dir", "-d"),
    dbt_dir: Path = typer.Option(DEFAULT_DBT_DIR, "--dbt-dir"),
    reports_dir: Path = typer.Option(DEFAULT_REPORTS_DIR, "--reports-dir", "-r"),
    pages_per_cat: int = typer.Option(10),
    review_products: int = typer.Option(35),
    review_pages: int = typer.Option(6),
) -> None:
    """Run full pipeline: Ingest -> dbt Transform & Test -> Quality -> Benchmark -> Plots."""
    ingest_cmd(
        data_dir=data_dir,
        pages_per_cat=pages_per_cat,
        review_products=review_products,
        review_pages=review_pages,
        verbose=False,
    )
    transform_cmd(data_dir=data_dir, dbt_dir=dbt_dir, no_tests=False)
    quality_cmd(data_dir=data_dir, reports_dir=reports_dir)
    benchmark_cmd(data_dir=data_dir, reports_dir=reports_dir, scale=20)
    plots_cmd(data_dir=data_dir, reports_dir=reports_dir)


if __name__ == "__main__":
    app()
