-- How far can the free global model be trusted? Station days it calls above Vietnam's daily limit,
-- against what the stations measured.
select
    city,
    count(*) as station_days,
    avg(pm25) as measured_pm25,
    avg(model_pm25) as model_pm25,
    corr(pm25, model_pm25) as correlation,
    avg(abs(pm25 - model_pm25)) as mean_absolute_error,
    count(*) filter (above_vietnam_limit and model_pm25 > vietnam_limit) as both_above,
    count(*) filter (above_vietnam_limit and model_pm25 <= vietnam_limit) as missed,
    count(*) filter (not above_vietnam_limit and model_pm25 > vietnam_limit) as false_alarm,
    count(*) filter (not above_vietnam_limit and model_pm25 <= vietnam_limit) as both_below
from {{ ref('fct_air_daily') }}
where model_pm25 is not null
group by city
