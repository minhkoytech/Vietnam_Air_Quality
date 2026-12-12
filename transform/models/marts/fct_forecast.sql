-- Every forecast as it was made, per run, station and day, next to what was measured later. Runs start in
-- April 2026, where Open-Meteo's archive starts.
with model_daily as (
    select run_at, city, first_day, hour_start::date as day, avg(model_pm25) as model_pm25
    from {{ ref('stg_model_forecast') }}
    group by run_at, city, first_day, day
    having count(*) = 24
)

select
    m.run_at,
    f.station_id,
    m.city,
    m.day,
    m.day - m.first_day as days_ahead,
    m.model_pm25,
    f.recent_pm25,
    f.factor * m.model_pm25 as forecast_pm25,
    f.factor * m.model_pm25 * c.range_low as low_pm25,
    f.factor * m.model_pm25 * c.range_high as high_pm25,
    c.is_useful,
    l.daily_limit as vietnam_limit,
    d.pm25 as measured_pm25
from model_daily as m
inner join {{ ref('int_station_factor') }} as f on f.city = m.city and f.made_on = m.first_day
inner join {{ ref('mart_forecast_check') }} as c on c.city = m.city
inner join {{ ref('pm25_limits') }} as l
    on l.standard = 'vietnam' and m.day between l.valid_from and l.valid_to
left join {{ ref('fct_air_daily') }} as d on d.station_id = f.station_id and d.day = m.day
