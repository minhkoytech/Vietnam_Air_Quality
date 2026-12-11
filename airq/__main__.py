"""python -m airq            load, build and export
python -m airq load       only fetch new data (likewise: build, export)"""

import argparse
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import duckdb

from airq import config, open_meteo, openaq
from airq.build import build
from airq.export import TARGET, export

log = logging.getLogger("airq")


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("install httpfs; load httpfs")
    con.execute("set preserve_insertion_order = false; set memory_limit = '2GB'; set threads = 8")
    return con


def load_station(station_id: int) -> tuple[int, list[str]]:
    with connect() as con:
        return station_id, openaq.load_station(con, station_id)


def load() -> None:
    with ThreadPoolExecutor(4) as pool:
        for station_id, months in pool.map(load_station, config.station_ids()):
            if months:
                log.info("station %s: rebuilt %s", station_id, ", ".join(months))
    today = datetime.now(UTC).date()
    with connect() as con:
        for source in (open_meteo.CAMS, open_meteo.WEATHER):
            for city in config.cities():
                months = open_meteo.load_city(con, source, city, today)
                log.info("%s %s: wrote %s month(s)", source.name, city.city, len(months))
        run_at = open_meteo.latest_run()
        for city in config.cities():
            saved = open_meteo.load_forecast(con, city, run_at)
            log.info("forecast %s: run %s %s", city.city, run_at, "saved" if saved else "already saved")
        points = config.map_points()
        for source in (open_meteo.CAMS, open_meteo.WEATHER_FORECAST):
            open_meteo.load_map(con, source, points, today)
            log.info("map: %s for %s points", source.name, len(points))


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
