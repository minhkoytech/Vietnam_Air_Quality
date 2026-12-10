-- When is the air best? Each hour is compared with the mean of its own station and day, so a
-- station that closes, or a bad week, cannot tilt the curve. Every station counts once.
with ratios as (
    select
        h.city,
        h.station_id,
        h.hour_of_day,
        avg(h.pm25 / d.pm25) as ratio,
        avg(h.model_pm25 / nullif(d.model_pm25, 0)) as model_ratio
    from {{ ref('fct_air_hourly') }} as h
    inner join {{ ref('fct_air_daily') }} as d using (station_id, day)
    group by h.city, h.station_id, h.hour_of_day
    having count(*) >= 100
)

select
    city,
    hour_of_day,
    avg(ratio) - 1 as vs_day_mean,
    quantile_cont(ratio, 0.25) - 1 as lower_quartile,
    quantile_cont(ratio, 0.75) - 1 as upper_quartile,
    avg(model_ratio) - 1 as model_vs_day_mean,
    count(*) as stations
from ratios
group by city, hour_of_day
