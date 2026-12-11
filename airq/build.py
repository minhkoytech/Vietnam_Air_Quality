"""Run dbt in its own process: inside this one it would keep the warehouse file locked."""

import os
import subprocess
import sys
from pathlib import Path

from airq.config import RAW, ROOT, WAREHOUSE


def build(raw: Path = RAW, warehouse: Path = WAREHOUSE, check_freshness: bool = True) -> None:
    """Build every dbt model and run every dbt test. Raises if one of them fails."""
    transform = ROOT / "transform"
    dbt = Path(sys.executable).with_name("dbt")
    settings = {
        "AIRQ_RAW": raw.as_posix(),
        "AIRQ_WAREHOUSE": warehouse.as_posix(),
        "AIRQ_CHECK_FRESHNESS": str(check_freshness).lower(),
        "DBT_TARGET_PATH": (warehouse.parent / "dbt").as_posix(),
        "DBT_LOG_PATH": (warehouse.parent / "dbt" / "logs").as_posix(),
    }
    subprocess.run(
        # Without a full refresh, a new column in a seed file fails against yesterday's table.
        [dbt, "build", "--full-refresh", "--project-dir", transform, "--profiles-dir", transform],
        env=os.environ | settings,
        check=True,
    )
