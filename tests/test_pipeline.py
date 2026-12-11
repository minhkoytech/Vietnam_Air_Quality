"""Build the whole warehouse from 110 invented days with known faults, and check each is caught."""

import math

import duckdb
import pytest

from airq.build import build
from airq.config import station_ids
from airq.export import export

HANOI = [2161290, 2161291, 2161292, 2161293, 7441]
HCMC = 3276359
DAYS = 110  # the hour-of-day table asks for at least 100
STEADY, STUCK, BROKEN, CODES, EMBASSY = HANOI


def station_rows(hours: int):
    """Clean air in the afternoon, the same shape everywhere, then one fault per station."""
    for station in [*HANOI, HCMC]:
        for hour in range(hours):
            clock = hour % 24
            level = 40 + 10 * math.sin(hour / 37) + 8 * math.cos((clock - 20) / 24 * 2 * math.pi)
            if station == STUCK and 100 <= hour < 108:
                level = 33.3
            elif station == BROKEN:
                level = 40 + (hour * 7919) % 23  # plausible numbers that follow nothing
            elif station == CODES and hour < 48:
                level = [-999, -9999, 985, -3][hour % 4]
            elif station == CODES and hour == 50:
                level = 4238
            yield station, hour, round(level, 4)


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory):
    folder = tmp_path_factory.mktemp("airq")
    raw = folder / "raw"
    con = duckdb.connect()
    con.execute("set timezone = 'Asia/Ho_Chi_Minh'")
    hours = DAYS * 24
    start = "2025-12-02 00:00:00+07"
    con.execute("create table readings (station_id integer, h integer, value double)")
    columns = [list(column) for column in zip(*station_rows(hours), strict=True)]
    con.execute("insert into readings select unnest(?), unnest(?), unnest(?)", columns)
    for station in [*HANOI, HCMC]:
        target = raw / "openaq" / f"station_id={station}"
        target.mkdir(parents=True)
        # Stamped at the END of the hour, like the archive.
        con.execute(
            f"""copy (
                select 'pm25' as parameter, value,
                       timestamptz '{start}' + to_hours(h + 1) as datetime
                from readings where station_id = {station}
            ) to '{(target / "all.parquet").as_posix()}'"""
        )
    for city in ("hanoi", "hcmc"):
        for source, columns in {
            "cams": "60.0 as pm2_5, 80.0 as pm10",
            "weather": """20.0 as temperature_2m, 80.0 as relative_humidity_2m, 0.0 as precipitation,
                1.0 + (h // 24) % 4 as wind_speed_10m, 90.0 as wind_direction_10m,
                500.0 as boundary_layer_height""",
        }.items():
            target = raw / source / f"city={city}"
            target.mkdir(parents=True)
            con.execute(
                f"""copy (
                    select timestamptz '{start}' + to_hours(h) as observed_at, {columns}
                    from range({hours}) as t(h)
                ) to '{(target / "all.parquet").as_posix()}'"""
            )

        # A run at 19:00 on the last measured day, saying twice the usual level from the next midnight on.
        target = raw / "cams_forecast" / f"city={city}"
        target.mkdir(parents=True)
        con.execute(
            f"""copy (
                select timestamptz '{start}' + to_hours({hours - 5}) as run_at,
                       timestamptz '{start}' + to_hours({hours - 5} + h) as observed_at,
                       case when h < 5 then 60.0 else 120.0 end as pm2_5
                from range(60) as t(h)
            ) to '{(target / "run.parquet").as_posix()}'"""
        )

    path = folder / "warehouse.duckdb"
    build(raw, path, check_freshness=False)
    return path


@pytest.fixture(scope="module")
def con(warehouse):
    with duckdb.connect(str(warehouse), read_only=True) as connection:
        connection.execute("set timezone = 'Asia/Ho_Chi_Minh'")
        yield connection


def one(con, sql):
    return con.execute(sql).fetchone()


def test_the_invented_stations_are_real_ones():
    assert {*HANOI, HCMC} <= set(station_ids())


def test_a_reading_belongs_to_the_hour_that_ends_at_its_stamp(con):
    first = one(con, "select min(hour_start)::varchar from int_station_hourly")
    assert first == ("2025-12-02 00:00:00+07",)


def test_every_fault_gets_its_own_label(con):
    counts = dict(
        con.execute(
            f"select quality, count(*) from int_station_hourly where station_id = {CODES} group by 1"
        ).fetchall()
    )
    assert counts == {"error_code": 36, "negative": 12, "out_of_range": 1, "ok": DAYS * 24 - 49}
    assert one(
        con, f"select count(*) from int_station_hourly where station_id = {STUCK} and quality = 'stuck'"
    ) == (8,)


def test_a_sensor_that_follows_nobody_is_left_out(con):
    checks = con.execute(
        "select station_id, list(distinct peer_check) from int_station_month group by 1 order by 1"
    ).fetchall()
    assert dict(checks) == {
        STEADY: ["accepted"], STUCK: ["accepted"], CODES: ["accepted"], EMBASSY: ["accepted"],
        BROKEN: ["rejected"], HCMC: ["not_compared"],
    }  # fmt: skip
    assert one(con, f"select count(*) from fct_air_hourly where station_id = {BROKEN}") == (0,)


def test_a_day_needs_18_good_hours(con):
    days = con.execute(
        f"select day::varchar from fct_air_daily where station_id = {CODES} order by 1 limit 1"
    )
    assert days.fetchone() == ("2025-12-04",)


def test_the_limit_changes_with_the_new_year(con):
    limits = con.execute(
        "select year(day), any_value(vietnam_limit) from fct_air_daily group by 1 order by 1"
    )
    assert limits.fetchall() == [(2025, 50.0), (2026, 45.0)]


def test_the_evening_peak_is_found(con):
    worst = one(con, "select arg_max(hour_of_day, vs_day_mean) from mart_hour_of_day where city = 'hanoi'")
    assert worst[0] in (19, 20, 21)


def test_a_forecast_is_the_model_times_the_usual_ratio_of_the_station(con):
    # The newest day a forecast may use is 4 days old: later ones are not published yet that morning.
    usual = one(
        con,
        f"""select exp(avg(ln(pm25 / 60))), count(*) from fct_air_daily where station_id = {STEADY}
            and day between date '2026-03-22' - 31 and date '2026-03-22' - 4""",
    )
    rows = con.execute(
        f"""select day::varchar, days_ahead, forecast_pm25 / 120, low_pm25 < forecast_pm25,
                   measured_pm25 from fct_forecast where station_id = {STEADY} order by day"""
    ).fetchall()
    assert usual[1] == 28
    assert rows == [  # 55 hours hold two full days; the third is cut off
        ("2026-03-22", 0, pytest.approx(usual[0]), True, None),
        ("2026-03-23", 1, pytest.approx(usual[0]), True, None),
    ]


def test_a_station_without_trusted_days_gets_no_forecast(con):
    assert one(con, f"select count(*) from fct_forecast where station_id = {BROKEN}") == (0,)


def test_the_export_holds_every_trusted_day(con, warehouse, tmp_path):
    data = export(warehouse, tmp_path / "data.json")
    assert len(data["daily"]["rows"]) == one(con, "select count(*) from fct_air_daily")[0]
    assert (tmp_path / "data.json").stat().st_size > 0
