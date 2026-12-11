"""Copy hourly model PM2.5 and weather for each city from Open-Meteo into monthly Parquet files.

Air quality is the CAMS global model (45 km grid, 3-hour steps that Open-Meteo interpolates to
hours). Weather is the ERA5 reanalysis, with a short-range forecast filling the latest days. Both
revise recent values, so every run loads again from the first day of the month of `today - 10`.

Open-Meteo does not keep old CAMS forecasts, so each model run is also saved here as it was issued.
That is the only way to find out later how good the forecasts were.

The map of Vietnam needs the next days for some 300 points. Only the newest values matter there, so each
run replaces them.
"""

import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import duckdb

from airq.config import FIRST_DAY, RAW, City, MapPoint
from airq.web import get

REVISED_DAYS = 10


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    variables: tuple[str, ...]
    options: tuple[tuple[str, str], ...] = ()


CAMS = Source(
    "cams",
    "https://air-quality-api.open-meteo.com/v1/air-quality",
    ("pm2_5", "pm10"),
    (("domains", "cams_global"),),
)
CAMS_STATUS = "https://air-quality-api.open-meteo.com/data/cams_global/static/meta.json"
FORECAST_DAYS = 5
WEATHER = Source(
    "weather",
    "https://archive-api.open-meteo.com/v1/archive",
    (
        "temperature_2m",
        "relative_humidity_2m",
        "precipitation",
        "wind_speed_10m",
        "wind_direction_10m",
        "boundary_layer_height",
    ),
    (("wind_speed_unit", "ms"),),
)
WEATHER_FORECAST = Source(
    "weather_forecast",
    "https://api.open-meteo.com/v1/forecast",
    ("temperature_2m", "precipitation", "wind_speed_10m"),
    (("wind_speed_unit", "ms"),),
)
MAP_DAYS = 3


def first_day_to_load(folder: Path, today: date) -> date:
    """Everything on the first run; afterwards only the months that may still be revised."""
    if not any(folder.glob("*.parquet")):
        return FIRST_DAY
    return max(FIRST_DAY, (today - timedelta(days=REVISED_DAYS)).replace(day=1))


def build_url(source: Source, places: Sequence[City | MapPoint], start: date, end: date) -> str:
    return f"{source.url}?" + urlencode(
        {
            "latitude": ",".join(str(place.latitude) for place in places),
            "longitude": ",".join(str(place.longitude) for place in places),
            "hourly": ",".join(source.variables),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "timeformat": "unixtime",
            "timezone": "GMT",
            **dict(source.options),
        },
        safe=",",
    )


def read_answer(con: duckdb.DuckDBPyConnection, source: Source, body: bytes) -> None:
    """Put one API answer into the temporary table `answer`, one row per place and hour."""
    places = json.loads(body)
    if isinstance(places, dict):  # one place comes back without a list around it
        places = [places]
    missing = [name for name in source.variables if any(name not in place["hourly"] for place in places)]
    if missing:
        raise RuntimeError(f"{source.name}: the answer has no {', '.join(missing)}")

    with tempfile.TemporaryDirectory() as directory:
        answer = Path(directory) / "hourly.json"
        answer.write_text(json.dumps([{"position": i, **place["hourly"]} for i, place in enumerate(places)]))
        types = ", ".join(f"{name}: 'DOUBLE[]'" for name in source.variables)
        con.execute(
            f"""
            create or replace temp table answer as
            select position, to_timestamp(unnest(time)) as observed_at,
                   {", ".join(f"unnest({name}) as {name}" for name in source.variables)}
            from read_json(
                $path, columns = {{position: 'INTEGER', time: 'BIGINT[]', {types}}},
                maximum_object_size = 100000000
            )
            """,
            {"path": answer.as_posix()},
        )


def write_months(con: duckdb.DuckDBPyConnection, source: Source, body: bytes, folder: Path) -> list[str]:
    """Split one API answer into a Parquet file per month (UTC)."""
    read_answer(con, source, body)
    folder.mkdir(parents=True, exist_ok=True)
    months = [
        month
        for (month,) in con.execute(
            "select distinct strftime(observed_at at time zone 'UTC', '%Y-%m') from answer order by 1"
        ).fetchall()
    ]
    for month in months:
        target = folder / f"{month}.parquet"
        temporary = target.with_suffix(".tmp")
        con.execute(
            f"""
            copy (
                select * exclude (position) from answer
                where strftime(observed_at at time zone 'UTC', '%Y-%m') = '{month}'
                order by observed_at
            ) to '{temporary.as_posix()}' (format parquet, compression zstd)
            """
        )
        os.replace(temporary, target)
    return months


def load_city(
    con: duckdb.DuckDBPyConnection, source: Source, city: City, today: date, fetch=get
) -> list[str]:
    folder = RAW / source.name / f"city={city.city}"
    start = first_day_to_load(folder, today)
    return write_months(con, source, fetch(build_url(source, [city], start, today)), folder)


def latest_run(fetch=get) -> datetime:
    """Start time of the newest CAMS run. There are two a day, at 00 and 12 UTC."""
    return datetime.fromtimestamp(json.loads(fetch(CAMS_STATUS))["last_run_initialisation_time"], UTC)


def load_forecast(con: duckdb.DuckDBPyConnection, city: City, run_at: datetime, fetch=get) -> bool:
    """Save what one CAMS run says about the days ahead. A saved run is never written again."""
    target = RAW / "cams_forecast" / f"city={city.city}" / f"{run_at:%Y-%m-%dT%H}.parquet"
    if target.exists():
        return False
    start = run_at.date()
    read_answer(con, CAMS, fetch(build_url(CAMS, [city], start, start + timedelta(days=FORECAST_DAYS))))
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    # Hours before the run started come from older runs, and hours after its end are empty.
    con.execute(
        f"""
        copy (
            select to_timestamp({run_at.timestamp():.0f}) as run_at, observed_at, pm2_5 from answer
            where observed_at >= to_timestamp({run_at.timestamp():.0f}) and pm2_5 is not null
            order by observed_at
        ) to '{temporary.as_posix()}' (format parquet, compression zstd)
        """
    )
    os.replace(temporary, target)
    return True


def load_map(
    con: duckdb.DuckDBPyConnection, source: Source, points: Sequence[MapPoint], today: date, fetch=get
) -> None:
    """Replace the values the map shows. Starts a day early, so today is whole in Vietnam too."""
    start, end = today - timedelta(days=1), today + timedelta(days=MAP_DAYS)
    url = build_url(source, points, start, end)
    if source is WEATHER_FORECAST:
        # "nan" asks for the mean height of the model's own cell instead of the height of the point.
        heights = ["nan" if point.elevation_m is None else str(point.elevation_m) for point in points]
        url += "&elevation=" + ",".join(heights)
    read_answer(con, source, fetch(url))
    answered = con.execute("select count(distinct position) from answer").fetchone()[0]
    if answered != len(points):
        raise RuntimeError(f"{source.name}: asked for {len(points)} map points, got {answered}")

    target = RAW / "map" / f"{source.name}.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    con.execute(
        f"""
        copy (
            select ($ids::integer[])[position + 1] as point_id, * exclude (position) from answer
            order by position, observed_at
        ) to '{temporary.as_posix()}' (format parquet, compression zstd)
        """,
        {"ids": [point.point_id for point in points]},
    )
    os.replace(temporary, target)
