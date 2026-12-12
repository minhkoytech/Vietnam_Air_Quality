-- How the real forecasts did, next to the two simpler guesses on the same days. Each station day counts
-- once, with the newest forecast from the day before, however many runs said something about it.
with last_forecast as (
    select *
    from {{ ref('fct_forecast') }}
    where days_ahead = 0 and measured_pm25 is not null
    qualify row_number() over (partition by station_id, day order by run_at desc) = 1
)

select
    city,
    any_value(is_useful) as is_useful,
    count(distinct day) as days,
    min(day) as first_day,
    count(*) as station_days,
    avg(abs(forecast_pm25 - measured_pm25)) as forecast_error,
    avg(abs(model_pm25 - measured_pm25)) as model_error,
    avg(abs(recent_pm25 - measured_pm25)) as recent_mean_error,
    count(*) filter (forecast_pm25 > vietnam_limit) as warned,
    count(*) filter (measured_pm25 > vietnam_limit) as above_limit,
    count(*) filter (forecast_pm25 > vietnam_limit and measured_pm25 > vietnam_limit) as warned_and_above
from last_forecast
group by city
