"""Copy station readings from the OpenAQ archive (public S3 bucket) into monthly Parquet files.

The archive holds one gzipped CSV per station per day, published 72 hours after the day ends.
Files can also arrive or change much later, so each run compares the archive's listing with what
was loaded before and rebuilds only the months that differ. Values are kept exactly as published,
including error codes such as -999: cleaning happens in dbt, where it can be seen and tested.
"""

import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from urllib.parse import quote

import duckdb

from airq.config import FIRST_DAY, RAW, STATE
from airq.web import get

ARCHIVE = "https://openaq-data-archive.s3.amazonaws.com/"
XMLNS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
KEY = re.compile(r"locationid=(\d+)/year=(\d{4})/month=(\d{2})/")

COLUMNS = {
    "location_id": "INTEGER",
    "sensors_id": "INTEGER",
    "location": "VARCHAR",
    "datetime": "TIMESTAMPTZ",
    "lat": "DOUBLE",
    "lon": "DOUBLE",
    "parameter": "VARCHAR",
    "units": "VARCHAR",
    "value": "DOUBLE",
}


def list_files(station_id: int, since: date = FIRST_DAY, fetch=get) -> dict[str, str]:
    """Every file of a station from `since`'s month on, as {key: etag}."""
    prefix = f"records/csv.gz/locationid={station_id}/"
    start = f"{prefix}year={since.year}/month={since.month:02d}/"
    url = f"{ARCHIVE}?list-type=2&prefix={quote(prefix)}&start-after={quote(start)}"
    files, token = {}, None
    while True:
        page = ET.fromstring(fetch(url + (f"&continuation-token={quote(token, safe='')}" if token else "")))
        for item in page.iterfind("s3:Contents", XMLNS):
            files[item.findtext("s3:Key", namespaces=XMLNS)] = item.findtext(
                "s3:ETag", namespaces=XMLNS
            ).strip('"')
        token = page.findtext("s3:NextContinuationToken", namespaces=XMLNS)
        if not token:
            return files


def month_of(key: str) -> str:
    _, year, month = KEY.search(key).groups()
    return f"{year}-{month}"


def changed_months(before: dict[str, str], now: dict[str, str]) -> list[str]:
    """Months with a file that is new, rewritten, or gone since the last load."""
    differing = {key for key, _ in before.items() ^ now.items()}
    return sorted({month_of(key) for key in differing})


def write_month(con: duckdb.DuckDBPyConnection, urls: list[str], target: Path) -> None:
    """Build one month's Parquet file, then swap it in, so a crash never leaves half a file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    # DuckDB reserves a 32 MB buffer per file by default; a thousand tiny files then need 25 GB.
    con.execute(
        f"""
        copy (
            select * from read_csv(
                $urls, columns = {COLUMNS}, header = true,
                buffer_size = 1000000, max_line_size = 100000
            )
            where parameter in ('pm25', 'pm10')
            order by parameter, datetime
        ) to '{temporary.as_posix()}' (format parquet, compression zstd)
        """,
        {"urls": urls},
    )
    os.replace(temporary, target)


def load_station(con: duckdb.DuckDBPyConnection, station_id: int) -> list[str]:
    """Bring one station up to date. Returns the months that were rebuilt."""
    state_file = STATE / "openaq" / f"{station_id}.json"
    before = json.loads(state_file.read_text()) if state_file.exists() else {}
    now = list_files(station_id)
    if not now and before:
        raise RuntimeError(f"station {station_id}: the archive lists no files, but had {len(before)}")

    months = changed_months(before, now)
    for month in months:
        target = RAW / "openaq" / f"station_id={station_id}" / f"{month}.parquet"
        urls = [ARCHIVE + quote(key) for key in sorted(now) if month_of(key) == month]
        if urls:
            write_month(con, urls, target)
        else:
            target.unlink(missing_ok=True)

    # Written last: if a month above fails, the next run sees the same differences and retries.
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(now, indent=0, sort_keys=True))
    return months
