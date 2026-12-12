"""Write what the web page needs from the warehouse into one JSON file."""

import json
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from airq.config import ROOT, WAREHOUSE

TARGET = ROOT / "site" / "data.json"

QUERIES = {
    "cities": "select city, city_name from cities order by city",
    "stations": """
        select station_id, station_name, city, network, first_month, last_month, used_hours,
               rejected_months
        from dim_station order by city, station_name
    """,
    "provinces": "select province_id, province, merged_from from provinces order by 1",
    "province_days": """
        select province_id, day, round(model_pm25, 1) as pm25, round(temperature_max_c, 1) as temperature,
               round(rain_mm, 1) as rain, round(wind_ms, 1) as wind
        from mart_map_province order by day, province_id
    """,
    "places": """
        select point_id, place, province_id, latitude, longitude
        from map_points where place is not null order by 1
    """,
    "place_days": """
        select point_id, day, round(model_pm25, 1) as pm25, round(temperature_max_c, 1) as temperature,
               round(rain_mm, 1) as rain, round(wind_ms, 1) as wind
        from mart_map where point_id in (select point_id from map_points where place is not null)
        order by day, point_id
    """,
    # The newest forecast, only for cities where it beats the station's recent mean.
    "forecast": """
        select station_id, day, round(forecast_pm25, 1) as pm25, round(low_pm25, 1) as low,
               round(high_pm25, 1) as high, vietnam_limit
        from fct_forecast
        where is_useful and run_at = (select max(run_at) from fct_forecast)
        order by day, pm25 desc
    """,
    "forecast_check": """
        select city, station_days, round(forecast_error, 1) as forecast_error,
               round(model_error, 1) as model_error, round(recent_mean_error, 1) as recent_mean_error,
               is_useful, warned, above_limit, warned_and_above
        from mart_forecast_check order by city
    """,
    # How the real forecasts did, now that those days are measured.
    "forecast_score": """
        select city, days, first_day, station_days, round(forecast_error, 1) as forecast_error,
               round(model_error, 1) as model_error, round(recent_mean_error, 1) as recent_mean_error,
               warned, warned_and_above
        from mart_forecast_score where is_useful order by city
    """,
    # Every station that has a trusted day in the newest week.
    "latest": """
        select station_id, day, round(pm25, 1) as pm25, vietnam_limit
        from fct_air_daily
        where day > (select max(day) from fct_air_daily) - 7
        qualify row_number() over (partition by station_id order by day desc) = 1
        order by city, pm25 desc
    """,
    "daily": "select station_id, day, round(pm25, 1) as pm25 from fct_air_daily order by 1, 2",
    "limits": "select standard, valid_from, valid_to, daily_limit from pm25_limits",
    "hour_of_day": """
        select city, hour_of_day, round(100 * vs_day_mean, 1) as percent, stations
        from mart_hour_of_day order by city, hour_of_day
    """,
    "wind": """
        select wind_group, round(wind_from_ms, 1) as from_ms, round(wind_to_ms, 1) as to_ms,
               round(100 * vs_month_mean, 1) as percent, calendar_days
        from mart_wind order by wind_group
    """,
    "model": """
        select city, station_days, both_above, missed, false_alarm, round(correlation, 2) as correlation
        from mart_model_check order by city
    """,
    # Share of all hours in the month that could be used.
    "coverage": """
        select station_id, strftime(month, '%Y-%m') as month, peer_check,
               round(good_hours / (24 * day(last_day(month))), 2) as share
        from int_station_month order by 1, 2
    """,
    "quality": """
        select quality, count(*) as station_hours from int_station_hourly group by 1 order by 2 desc
    """,
    # The page compares the age with the reader's clock, so a page that stopped updating says so itself.
    "sources": """
        select source, max_age_hours,
               strftime(newest_at at time zone 'UTC', '%Y-%m-%dT%H:%M:%SZ') as newest_at
        from mart_source order by source
    """,
    "scheduled_runs": """
        select count(*) as runs, count(failed_steps) as failed, round(max(hours_late), 1) as most_hours_late,
               min(run_started_at)::date as first_day
        from mart_run where trigger = 'schedule' and run_started_at > now() - interval 30 day
    """,
}


def late_sources(warehouse: Path = WAREHOUSE) -> list[tuple[str, str]]:
    """Sources with nothing new for longer than `sources.csv` allows, and the time of their newest data."""
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(
            """select source, coalesce(newest_at::varchar, 'the start')
               from mart_source where is_late order by source"""
        ).fetchall()


def export(warehouse: Path = WAREHOUSE, target: Path = TARGET) -> dict:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        con.execute("set timezone = 'Asia/Ho_Chi_Minh'")
        data = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds")}
        for name, sql in QUERIES.items():
            result = con.execute(sql)
            columns = [column[0] for column in result.description]
            # Columns once, then rows: a third of the size of one object per row.
            data[name] = {"columns": columns, "rows": [list(row) for row in result.fetchall()]}
    if not data["daily"]["rows"]:
        raise RuntimeError("the warehouse has no trusted station day, so there is nothing to show")
    target.write_text(
        json.dumps(data, default=str, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    return data
