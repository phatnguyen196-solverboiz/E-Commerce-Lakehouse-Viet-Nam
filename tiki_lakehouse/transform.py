"""dbt runner orchestrating Silver -> SCD2 Snapshot -> Gold Star Schema -> dbt test."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import DEFAULT_DATA_DIR, DEFAULT_DBT_DIR


def _run_dbt(args: list[str], dbt_dir: Path, data_dir: Path) -> subprocess.CompletedProcess:
    dbt_dir = Path(dbt_dir).resolve()
    data_dir = Path(data_dir).resolve()
    env = {
        **os.environ,
        "TIKI_DUCKDB_PATH": (data_dir / "lakehouse.duckdb").as_posix(),
        "TIKI_BRONZE_DIR": (data_dir / "bronze").as_posix(),
    }
    cmd = ["dbt", *args, "--profiles-dir", str(dbt_dir), "--project-dir", str(dbt_dir)]
    res = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"dbt {' '.join(args)} failed (code {res.returncode}):\n{res.stdout}\n{res.stderr}"
        )
    return res


def run_transform(
    data_dir: Path = DEFAULT_DATA_DIR,
    dbt_dir: Path = DEFAULT_DBT_DIR,
    run_tests: bool = True,
) -> dict[str, str]:
    """Execute full Medallion DAG: Silver -> SCD2 Snapshot -> Gold -> dbt test."""
    out: dict[str, str] = {}
    # 1. Build Silver first (staging + quarantine)
    out["silver"] = _run_dbt(["run", "--select", "path:models/silver"], dbt_dir, data_dir).stdout
    # 2. Capture SCD Type 2 snapshot over Silver products
    out["snapshot"] = _run_dbt(["snapshot"], dbt_dir, data_dir).stdout
    # 3. Build Gold Star Schema + analytical marts
    out["gold"] = _run_dbt(["run", "--select", "path:models/gold"], dbt_dir, data_dir).stdout
    # 4. Run all schema & custom contract tests
    if run_tests:
        out["test"] = _run_dbt(["test"], dbt_dir, data_dir).stdout
    return out
