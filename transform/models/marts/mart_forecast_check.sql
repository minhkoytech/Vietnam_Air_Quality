-- Would the forecast have worked? Every past station day, forecast from what was known that morning.
-- The model values are the last ones issued for that day, because older forecasts were not kept, so a
-- real forecast can be somewhat worse. fct_forecast collects the real ones.
with model_daily as (
    select city, hour_start::date as day, avg(model_pm25) as model_pm25
    from {{ ref('stg_model_hourly') }}
    group by city, day
    having count(*) = 24
),

past as (
    select
        d.city,
        d.day,
        d.pm25,
        d.vietnam_limit,
        m.model_pm25,
        f.recent_pm25,
        f.factor * m.model_pm25 as forecast_pm25
    from {{ ref('fct_air_daily') }} as d
    inner join {{ ref('int_station_factor') }} as f on f.station_id = d.station_id and f.made_on = d.day
    inner join model_daily as m on m.city = d.city and m.day = d.day
)

select
    city,
    count(*) as station_days,
    avg(abs(forecast_pm25 - pm25)) as forecast_error,
    avg(abs(model_pm25 - pm25)) as model_error,
    avg(abs(recent_pm25 - pm25)) as recent_mean_error,
    -- A forecast is worth showing only if it beats repeating the station's recent mean.
    forecast_error < recent_mean_error as is_useful,
    -- 8 days out of 10 fell between these two, as a multiple of the forecast.
    quantile_cont(pm25 / forecast_pm25, 0.1) as range_low,
    quantile_cont(pm25 / forecast_pm25, 0.9) as range_high,
    count(*) filter (forecast_pm25 > vietnam_limit) as warned,
    count(*) filter (pm25 > vietnam_limit) as above_limit,
    count(*) filter (forecast_pm25 > vietnam_limit and pm25 > vietnam_limit) as warned_and_above
from past
group by city
