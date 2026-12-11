"""python -m airq            load, build and export
python -m airq load       only fetch new data (likewise: build, export)"""

import argparse
import logging

from airq.build import build
from airq.export import TARGET, export
from airq.load import LOADERS

log = logging.getLogger("airq")


def load() -> None:
    for loader in LOADERS.values():
        loader()


def publish() -> None:
    data = export()
    log.info("%s: %s station days", TARGET.name, len(data["daily"]["rows"]))


STEPS = {"load": load, "build": build, "export": publish}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="python -m airq", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("step", nargs="?", choices=STEPS, help="run one step instead of all three")
    chosen = parser.parse_args().step
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    for name, step in STEPS.items():
        if chosen in (None, name):
            step()
