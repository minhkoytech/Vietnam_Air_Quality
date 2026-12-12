"""Bring every source up to date. The sources do not depend on each other, so one can fail alone."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import duckdb

from airq import config, open_meteo, openaq

log = logging.getLogger("airq")

# After this many failed stations the archive itself is down, and waiting for the rest is useless.
GIVE_UP_AFTER = 4


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("install httpfs; load httpfs")
    con.execute("set preserve_insertion_order = false; set memory_limit = '2GB'; set threads = 8")
    return con


def load_stations() -> int:
    """Load every station that answers, then raise if one did not."""
    problems: dict[int, Exception] = {}

    def load_one(station_id: int) -> list[str]:
        if len(problems) >= GIVE_UP_AFTER:
            return []
        try:
            with connect() as con:
                return openaq.load_station(con, station_id)
        except Exception as problem:
            problems[station_id] = problem
            return []

    stations, files = config.station_ids(), 0
    with ThreadPoolExecutor(4) as pool:
        for station_id, months in zip(stations, pool.map(load_one, stations), strict=True):
            files += len(months)
            if months:
                log.info("station %s: rebuilt %s", station_id, ", ".join(months))
    if problems:
        station_id, problem = next(iter(problems.items()))
        raise RuntimeError(f"{len(problems)} stations failed, the first was {station_id}: {problem}")
    return files


def load_forecast() -> int:
    cities = config.cities()
    with connect() as con:
        saved, missing = open_meteo.load_forecasts(con, cities, open_meteo.latest_run())
    log.info("forecast: saved %s run(s): %s", len(saved), ", ".join(f"{run:%Y-%m-%dT%H}" for run in saved))
    if missing:
        log.info("forecast: not in the archive: %s", ", ".join(f"{run:%Y-%m-%dT%H}" for run in missing))
    return len(saved) * len(cities)


def load_cities(source: open_meteo.Source) -> int:
    today, files = datetime.now(UTC).date(), 0
    with connect() as con:
        for city in config.cities():
            months = open_meteo.load_city(con, source, city, today)
            files += len(months)
            log.info("%s %s: wrote %s month(s)", source.name, city.city, len(months))
    return files


def load_map() -> int:
    points, today = config.map_points(), datetime.now(UTC).date()
    sources = (open_meteo.CAMS, open_meteo.WEATHER_FORECAST)
    with connect() as con:
        for source in sources:
            open_meteo.load_map(con, source, points, today)
            log.info("map: %s for %s points", source.name, len(points))
    return len(sources)


# The forecast comes first: until Open-Meteo archives the newest run, it can only be loaded now.
LOADERS = {
    "forecast": load_forecast,
    "stations": load_stations,
    "cams": lambda: load_cities(open_meteo.CAMS),
    "weather": lambda: load_cities(open_meteo.WEATHER),
    "map": load_map,
}
