-- One row per station and hour, for PM2.5. Stations report every hour or every 5 minutes.
with hourly as (
    select
        station_id,
        hour_start,
        avg(value) filter (quality = 'ok') as pm25,
        count(*) filter (quality = 'ok') as good_readings,
        count(*) as readings,
        min(quality) filter (quality <> 'ok') as main_problem -- error_code, then negative, then out_of_range
    from {{ ref('stg_station_readings') }}
    where parameter = 'pm25'
    group by station_id, hour_start
),

-- A normal hour for this station in this month: 1 reading, or 8 to 12 from a station that reports
-- every 5 minutes and loses some. An hour needs 75% of that.
expected as (
    select
        station_id,
        date_trunc('month', hour_start) as month,
        -- Not mode(): when two counts are equally common it picks either, so a rebuild could differ.
        quantile_disc(readings, 0.5) as readings_per_hour
    from hourly
    group by station_id, month
),

-- Consecutive hours with exactly the same value share a run number.
numbered as (
    select
        hourly.*,
        expected.readings_per_hour,
        date_diff('hour', timestamptz '2020-01-01 00:00:00+07', hour_start)
            - row_number() over (partition by hourly.station_id, pm25 order by hour_start) as run
    from hourly
    inner join expected
        on expected.station_id = hourly.station_id
        and expected.month = date_trunc('month', hourly.hour_start)
),

runs as (
    select
        *,
        count(*) over (partition by station_id, pm25, run) as run_hours
    from numbered
)

select
    station_id,
    hour_start,
    case
        when pm25 is null or good_readings < 0.75 * readings_per_hour
            then coalesce(main_problem, 'too_few_readings')
        when run_hours >= {{ var('stuck_hours') }} then 'stuck'
        else 'ok'
    end as quality,
    case when quality = 'ok' then pm25 end as pm25
from runs
