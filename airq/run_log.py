"""Write down how every step of every run went, next to the loaded data.

GitHub can start a scheduled run many hours late, and one source can fail while the others work. Without a
record, nobody could say how often. dbt turns this file into `mart_run` and `mart_source`.
"""

import json
import logging
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from airq.config import RAW

log = logging.getLogger("airq")


def planned_time(cron: str, started_at: datetime) -> datetime:
    """The last moment named by `cron` before a run began. Only for "minute hour * * *", in UTC."""
    minute, hour = (int(part) for part in cron.split()[:2])
    planned = started_at.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return planned if planned <= started_at else planned - timedelta(days=1)


class Run:
    def __init__(self, target: Path = RAW / "run_log.jsonl", started_at: datetime | None = None) -> None:
        self.target = target
        self.started_at = started_at or datetime.now(UTC)
        self.trigger = os.environ.get("GITHUB_EVENT_NAME", "local")
        cron = os.environ.get("AIRQ_SCHEDULE")
        self.planned_at = planned_time(cron, self.started_at) if cron else None
        self.failed: list[str] = []

    def step(self, name: str, work: Callable[[], int | None]) -> bool:
        """Do one piece of work and record it. A failure is recorded too, so the next step can still run.

        `work` may return how many files it wrote.
        """
        began, clock = datetime.now(UTC), time.monotonic()
        files, error = None, None
        try:
            files = work()
        except Exception as problem:
            log.exception("%s failed", name)
            error = f"{type(problem).__name__}: {problem}"
            if len(error) > 400:  # an address with 321 places in it, and the reason comes after it
                error = f"{error[:150]} ... {error[-250:]}"
            self.failed.append(name)
        record = {
            "run_started_at": self.started_at.isoformat(timespec="seconds"),
            "trigger": self.trigger,
            "planned_at": self.planned_at.isoformat(timespec="seconds") if self.planned_at else None,
            "step": name,
            "step_started_at": began.isoformat(timespec="milliseconds"),
            "seconds": round(time.monotonic() - clock, 1),
            "ok": error is None,
            "files": files,
            "error": error,
        }
        self.target.parent.mkdir(parents=True, exist_ok=True)
        with self.target.open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
        return error is None
