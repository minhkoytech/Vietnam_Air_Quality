-- The next days for every point of the map of Vietnam: dust from CAMS, weather from Open-Meteo.
select
    c.point_id,
    c.observed_at as hour_start,
    c.pm2_5 as model_pm25,
    w.temperature_2m as temperature_c,
    w.precipitation as rain_mm,
    w.wind_speed_10m as wind_ms
from read_parquet('{{ env_var("AIRQ_RAW") }}/map/cams.parquet') as c
inner join read_parquet('{{ env_var("AIRQ_RAW") }}/map/weather_forecast.parquet') as w
    on w.point_id = c.point_id and w.observed_at = c.observed_at
