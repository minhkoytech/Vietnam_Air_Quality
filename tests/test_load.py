"""The loaders, without the network."""

import csv
import json
from datetime import UTC, date, datetime, timedelta

import duckdb
import pytest

from airq import open_meteo, openaq
from airq.config import ROOT, SEEDS, City, MapPoint, map_points
from airq.web import StatusError

PAGE = """<?xml version="1.0"?>
<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">{items}{token}</ListBucketResult>"""
KEY = "records/csv.gz/locationid=7/year=2026/month={month:02d}/location-7-2026{month:02d}{day:02d}.csv.gz"


def item(month: int, day: int, etag: str) -> str:
    return f'<Contents><Key>{KEY.format(month=month, day=day)}</Key><ETag>"{etag}"</ETag></Contents>'


def test_listing_follows_every_page():
    pages = [
        PAGE.format(items=item(11, 30, "a"), token="<NextContinuationToken>x+/=</NextContinuationToken>"),
        PAGE.format(items=item(12, 1, "b"), token=""),
    ]
    asked = []

    def fetch(url):
        asked.append(url)
        return pages[len(asked) - 1].encode()

    files = openaq.list_files(7, since=date(2026, 11, 1), fetch=fetch)

    assert files == {KEY.format(month=11, day=30): "a", KEY.format(month=12, day=1): "b"}
    assert "continuation-token=x%2B%2F%3D" in asked[1]


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ({(11, 30): "a", (12, 1): "b"}, []),
        ({(11, 30): "a", (12, 1): "b", (12, 2): "c"}, ["2026-12"]),  # a new day
        ({(11, 30): "changed", (12, 1): "b"}, ["2026-11"]),  # an old day published again
        ({(12, 1): "b"}, ["2026-11"]),  # a day withdrawn
    ],
)
def test_only_months_that_differ_are_rebuilt(now, expected):
    def keys(files):
        return {KEY.format(month=month, day=day): etag for (month, day), etag in files.items()}

    assert openaq.changed_months(keys({(11, 30): "a", (12, 1): "b"}), keys(now)) == expected


def test_model_data_is_loaded_again_while_it_can_still_change(tmp_path):
    assert open_meteo.first_day_to_load(tmp_path, date(2026, 12, 10)) == date(2022, 8, 5)
    (tmp_path / "2026-11.parquet").touch()
    assert open_meteo.first_day_to_load(tmp_path, date(2026, 12, 10)) == date(2026, 11, 1)
    assert open_meteo.first_day_to_load(tmp_path, date(2026, 12, 25)) == date(2026, 12, 1)


def test_an_answer_is_split_by_month_and_loading_twice_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(open_meteo, "RAW", tmp_path)
    start = datetime(2026, 11, 30, 22, tzinfo=UTC)
    hours = [int((start + timedelta(hours=h)).timestamp()) for h in range(4)]
    body = json.dumps({"hourly": {"time": hours, "pm2_5": [1, 2, None, 4], "pm10": [5, 6, 7, 8]}}).encode()
    con = duckdb.connect()

    for _ in range(2):
        months = open_meteo.load_city(
            con, open_meteo.CAMS, City("hanoi", 21, 105), date(2026, 12, 1), fetch=lambda url: body
        )
        assert months == ["2026-11", "2026-12"]

    rows = con.execute(f"select pm2_5 from '{tmp_path.as_posix()}/cams/*/*.parquet' order by observed_at")
    assert rows.fetchall() == [(1,), (2,), (None,), (4,)]


def test_missing_forecast_runs_are_filled_in_and_saved_once(tmp_path, monkeypatch):
    monkeypatch.setattr(open_meteo, "RAW", tmp_path)
    newest = open_meteo.latest_run(lambda url: b'{"last_run_initialisation_time": 1796904000}')
    assert newest == datetime(2026, 12, 10, 12, tzinfo=UTC)
    monkeypatch.setattr(open_meteo, "FIRST_RUN", datetime(2026, 12, 9, tzinfo=UTC))
    cities = [City("hanoi", 21, 105), City("hcmc", 10.8, 106.7)]
    asked = []

    def fetch(url):
        asked.append(url)
        if "run=2026-12-10T00:00" in url:
            raise StatusError(url, 400, "The requested model run is not available")
        if "run=2026-12-09T00:00" in url:  # in the archive, but empty
            hours = [int(datetime(2026, 12, 9, h, tzinfo=UTC).timestamp()) for h in range(3)]
            return json.dumps(
                [{"hourly": {"time": hours, "pm2_5": [None] * 3, "pm10": [None] * 3}}] * 2
            ).encode()
        run_at = datetime(2026, 12, 9, 12, tzinfo=UTC) if "single-runs" in url else newest
        midnight = run_at.replace(hour=0)
        hours = [int((midnight + timedelta(hours=h)).timestamp()) for h in range(16)]
        values = [*range(14), None, None]  # the run ends before the last hours asked for
        place = {"hourly": {"time": hours, "pm2_5": values, "pm10": values}}
        return json.dumps(
            [place, {"hourly": {**place["hourly"], "pm2_5": [v and v + 100 for v in values]}}]
        ).encode()

    con = duckdb.connect()
    saved, missing = open_meteo.load_forecasts(con, cities, newest, fetch)
    assert saved == [datetime(2026, 12, 9, 12, tzinfo=UTC), newest]
    assert missing == [datetime(2026, 12, 9, tzinfo=UTC), datetime(2026, 12, 10, tzinfo=UTC)]
    assert "single-runs-api" in asked[0] and "air-quality-api" in asked[3]

    # The next run asks only for the runs the archive did not have.
    assert open_meteo.load_forecasts(con, cities, newest, fetch) == ([], missing)
    assert len(asked) == 6

    files = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*.parquet"))
    assert files == [
        f"cams_forecast/city={city}/{run}.parquet"
        for city in ("hanoi", "hcmc")
        for run in ("2026-12-09T12", "2026-12-10T12")
    ]
    hcmc = tmp_path / "cams_forecast" / "city=hcmc" / "2026-12-10T12.parquet"
    rows = con.execute(f"select epoch(run_at), pm2_5 from '{hcmc.as_posix()}'")
    assert rows.fetchall() == [(newest.timestamp(), 112), (newest.timestamp(), 113)]


def test_the_map_keeps_each_value_with_its_own_point(tmp_path, monkeypatch):
    monkeypatch.setattr(open_meteo, "RAW", tmp_path)
    points = [MapPoint(7, 21.0, 105.8), MapPoint(3, 10.8, 106.7)]  # not in the order of their ids
    asked = []

    def fetch(url):
        asked.append(url)
        return json.dumps(
            [{"hourly": {"time": [0, 3600], "pm2_5": [v, v + 1], "pm10": [0, 0]}} for v in (70, 30)]
        ).encode()

    con = duckdb.connect()
    for _ in range(2):  # the second run replaces the first
        open_meteo.load_map(con, open_meteo.CAMS, points, date(2026, 12, 11), fetch)

    assert "latitude=21.0,10.8&longitude=105.8,106.7" in asked[0]
    assert "start_date=2026-12-10&end_date=2026-12-14" in asked[0]
    rows = con.execute(f"select point_id, pm2_5 from '{tmp_path.as_posix()}/map/cams.parquet'").fetchall()
    assert sorted(rows) == [(3, 30), (3, 31), (7, 70), (7, 71)]


def test_weather_is_asked_for_the_height_of_a_town_but_not_of_a_cell(tmp_path, monkeypatch):
    monkeypatch.setattr(open_meteo, "RAW", tmp_path)
    asked = []

    def fetch(url):
        asked.append(url)
        hourly = {"time": [0], "temperature_2m": [1], "precipitation": [1], "wind_speed_10m": [1]}
        return json.dumps([{"hourly": hourly}] * 2).encode()

    points = [MapPoint(37, 11.9, 108.4, 1500), MapPoint(68, 12.0, 108.4)]
    open_meteo.load_map(duckdb.connect(), open_meteo.WEATHER_FORECAST, points, date(2026, 12, 11), fetch)
    assert asked[0].endswith("&elevation=1500,nan")


def test_a_map_answer_with_a_place_missing_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(open_meteo, "RAW", tmp_path)
    body = json.dumps({"hourly": {"time": [0], "pm2_5": [1], "pm10": [1]}}).encode()
    points = [MapPoint(1, 21.0, 105.8), MapPoint(2, 10.8, 106.7)]
    with pytest.raises(RuntimeError, match="asked for 2 map points, got 1"):
        open_meteo.load_map(duckdb.connect(), open_meteo.CAMS, points, date(2026, 12, 11), lambda url: body)
    assert not (tmp_path / "map").exists()


def test_every_province_is_drawn_and_has_a_place():
    def ids(seed):
        with (SEEDS / seed).open(encoding="utf-8", newline="") as file:
            return {int(row["province_id"]) for row in csv.DictReader(file) if row["province_id"]}

    drawn = {shape["province_id"] for shape in json.loads((ROOT / "site" / "vietnam.json").read_text())}
    assert len(drawn) == 34
    assert drawn == ids("provinces.csv") == ids("map_points.csv") == ids("province_cells.csv")


def test_every_place_lies_in_a_cell_of_the_map():
    points = map_points()
    cells = {(p.latitude, p.longitude) for p in points if p.point_id > 67}
    assert len({p.point_id for p in points}) == len(points)
    outside = [
        p.point_id
        for p in points
        if p.point_id <= 67
        and not any(abs(p.latitude - a) <= 0.21 and abs(p.longitude - b) <= 0.21 for a, b in cells)
    ]
    assert outside == [66, 67]  # Hoàng Sa and Trường Sa are drawn as points of their own


def test_an_answer_without_the_asked_variable_is_an_error(tmp_path):
    body = json.dumps({"hourly": {"time": [0], "pm2_5": [1]}}).encode()
    with pytest.raises(RuntimeError, match="pm10"):
        open_meteo.write_months(duckdb.connect(), open_meteo.CAMS, body, tmp_path)
