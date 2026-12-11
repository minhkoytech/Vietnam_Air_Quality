"""python -m airq            load, build and export
python -m airq load       only fetch new data (likewise: build, export)"""

import argparse
import logging
import sys

from airq.build import build
from airq.export import TARGET, export, late_sources
from airq.load import LOADERS
from airq.run_log import Run

log = logging.getLogger("airq")


def publish() -> None:
    data = export()
    log.info("%s: %s station days", TARGET.name, len(data["daily"]["rows"]))


def check_freshness() -> None:
    late = late_sources()
    if late:
        raise RuntimeError("no new data: " + ", ".join(f"{name} since {since}" for name, since in late))


def main(chosen: str | None = None) -> int:
    """Run the chosen step, or all. Returns 1 if anything failed, even when the page could be built."""
    run = Run()
    if chosen in (None, "load"):
        for name, loader in LOADERS.items():
            run.step(name, loader)
    # A source that failed still has the files of the last run, so building goes on without it. Wrong data is
    # stopped by the dbt tests, and old data is marked on the page.
    if chosen in (None, "build"):
        run.step("build", build)
    if chosen in (None, "export") and "build" not in run.failed and run.step("export", publish):
        run.step("freshness", check_freshness)
    if run.failed:
        log.error("failed: %s", ", ".join(run.failed))
    return 1 if run.failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="python -m airq", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "step", nargs="?", choices=("load", "build", "export"), help="run one step instead of all three"
    )
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    sys.exit(main(parser.parse_args().step))
