-- PM2.5 from calm to windy days in Hanoi's polluted season (November to March). Days are compared
-- with the same station's mean for the same month.
with days as (
    select
        station_id,
        day,
        wind_ms,
        pm25 / avg(pm25) over (partition by station_id, date_trunc('month', day)) as ratio
    from {{ ref('fct_air_daily') }}
    where city = 'hanoi' and month(day) in (11, 12, 1, 2, 3) and wind_ms is not null
),

-- Cut points come from calendar days, not station days, so a month with many stations weighs once.
cuts as (
    select quantile_cont(wind_ms, [0.25, 0.5, 0.75]) as q
    from (select day, avg(wind_ms) as wind_ms from days group by day)
)

select
    1 + (wind_ms > q[1])::integer + (wind_ms > q[2])::integer + (wind_ms > q[3])::integer as wind_group,
    min(wind_ms) as wind_from_ms,
    max(wind_ms) as wind_to_ms,
    avg(ratio) - 1 as vs_month_mean,
    count(distinct day) as calendar_days,
    count(*) as station_days
from days
cross join cuts
group by wind_group
