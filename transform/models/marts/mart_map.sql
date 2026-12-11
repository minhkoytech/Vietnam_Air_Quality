-- One row per map point and day, only for days with all 24 hours of both dust and weather.
select
    point_id,
    hour_start::date as day,
    avg(model_pm25) as model_pm25,
    max(temperature_c) as temperature_max_c,
    sum(rain_mm) as rain_mm,
    avg(wind_ms) as wind_ms
from {{ ref('stg_map_hourly') }}
where model_pm25 is not null and temperature_c is not null and rain_mm is not null and wind_ms is not null
group by point_id, day
having count(*) = 24
