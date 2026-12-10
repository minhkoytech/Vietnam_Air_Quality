-- Trusted station hours next to what the model and the weather say for the same city and hour.
select
    h.station_id,
    s.city,
    h.hour_start,
    h.hour_start::date as day,
    hour(h.hour_start) as hour_of_day,
    h.pm25,
    m.model_pm25,
    w.temperature_c,
    w.humidity_pct,
    w.rain_mm,
    w.wind_ms,
    w.wind_from_deg,
    w.mixing_height_m
from {{ ref('int_station_hourly') }} as h
inner join {{ ref('stations') }} as s on s.station_id = h.station_id
inner join {{ ref('int_station_month') }} as c
    on c.station_id = h.station_id and c.month = date_trunc('month', h.hour_start)
left join {{ ref('stg_model_hourly') }} as m on m.city = s.city and m.hour_start = h.hour_start
left join {{ ref('stg_weather_hourly') }} as w on w.city = s.city and w.hour_start = h.hour_start
where h.quality = 'ok' and c.peer_check <> 'rejected'
