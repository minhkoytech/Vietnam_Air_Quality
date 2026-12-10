-- One row per station and day with enough good hours to give a fair daily mean.
with daily as (
    select
        station_id,
        city,
        day,
        count(*) as good_hours,
        avg(pm25) as pm25,
        max(pm25) as highest_hour,
        avg(model_pm25) as model_pm25,
        avg(wind_ms) as wind_ms,
        avg(mixing_height_m) as mixing_height_m,
        sum(rain_mm) as rain_mm
    from {{ ref('fct_air_hourly') }}
    group by station_id, city, day
    having count(*) >= {{ var('min_hours_per_day') }}
)

select
    d.*,
    vn.daily_limit as vietnam_limit,
    d.pm25 > vn.daily_limit as above_vietnam_limit,
    d.pm25 > who.daily_limit as above_who_limit
from daily as d
inner join {{ ref('pm25_limits') }} as vn
    on vn.standard = 'vietnam' and d.day between vn.valid_from and vn.valid_to
inner join {{ ref('pm25_limits') }} as who
    on who.standard = 'who' and d.day between who.valid_from and who.valid_to
