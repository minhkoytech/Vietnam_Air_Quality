"""What to load, from where, and where it goes."""

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
STATE = ROOT / "data" / "state"
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
SEEDS = ROOT / "transform" / "seeds"

# The CAMS global model starts in August 2022, so older station data has nothing to compare with.
FIRST_DAY = date(2022, 8, 5)


@dataclass(frozen=True)
class City:
    city: str
    latitude: float
    longitude: float


def cities() -> list[City]:
    with open(SEEDS / "cities.csv", encoding="utf-8", newline="") as f:
        return [
            City(row["city"], float(row["latitude"]), float(row["longitude"])) for row in csv.DictReader(f)
        ]


@dataclass(frozen=True)
class MapPoint:
    """A named place, or the centre of one 0.4 degree cell of the CAMS model over Vietnam.

    A cell has no elevation: its centre can be a mountain top that says little about the other 45 km.
    """

    point_id: int
    latitude: float
    longitude: float
    elevation_m: int | None = None


def map_points() -> list[MapPoint]:
    with open(SEEDS / "map_points.csv", encoding="utf-8", newline="") as f:
        return [
            MapPoint(
                int(row["point_id"]),
                float(row["latitude"]),
                float(row["longitude"]),
                int(row["elevation_m"]) if row["elevation_m"] else None,
            )
            for row in csv.DictReader(f)
        ]


def station_ids() -> list[int]:
    with open(SEEDS / "stations.csv", encoding="utf-8", newline="") as f:
        return [int(row["station_id"]) for row in csv.DictReader(f)]
