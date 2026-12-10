"""Copy hourly model PM2.5 and weather for each city from Open-Meteo into monthly Parquet files.

Air quality is the CAMS global model (45 km grid, 3-hour steps that Open-Meteo interpolates to
hours). Weather is the ERA5 reanalysis, with a short-range forecast filling the latest days. Both
revise recent values, so every run loads again from the first day of the month of `today - 10`.
"""

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

import duckdb

from airq.config import FIRST_DAY, RAW, City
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


def first_day_to_load(folder: Path, today: date) -> date:
    """Everything on the first run; afterwards only the months that may still be revised."""
    if not any(folder.glob("*.parquet")):
        return FIRST_DAY
    return max(FIRST_DAY, (today - timedelta(days=REVISED_DAYS)).replace(day=1))


def build_url(source: Source, city: City, start: date, end: date) -> str:
    return f"{source.url}?" + urlencode(
        {
            "latitude": city.latitude,
            "longitude": city.longitude,
            "hourly": ",".join(source.variables),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "timeformat": "unixtime",
            "timezone": "GMT",
            **dict(source.options),
        }
    )


def write_months(con: duckdb.DuckDBPyConnection, source: Source, body: bytes, folder: Path) -> list[str]:
    """Split one API answer into a Parquet file per month (UTC)."""
    hourly = json.loads(body)["hourly"]
    missing = [name for name in source.variables if name not in hourly]
    if missing:
        raise RuntimeError(f"{source.name}: the answer has no {', '.join(missing)}")

    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        answer = Path(directory) / "hourly.json"
        answer.write_text(json.dumps(hourly))
        types = ", ".join(f"{name}: 'DOUBLE[]'" for name in source.variables)
        con.execute(
            f"""
            create or replace temp table answer as
            select to_timestamp(unnest(time)) as observed_at,
                   {", ".join(f"unnest({name}) as {name}" for name in source.variables)}
            from read_json($path, columns = {{time: 'BIGINT[]', {types}}}, maximum_object_size = 100000000)
            """,
            {"path": answer.as_posix()},
        )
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
                select * from answer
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
    return write_months(con, source, fetch(build_url(source, city, start, today)), folder)
