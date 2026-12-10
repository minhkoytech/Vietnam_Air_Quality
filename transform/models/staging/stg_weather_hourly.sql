select
    city,
    observed_at as hour_start,
    temperature_2m as temperature_c,
    relative_humidity_2m as humidity_pct,
    precipitation as rain_mm,
    wind_speed_10m as wind_ms,
    wind_direction_10m as wind_from_deg,
    boundary_layer_height as mixing_height_m
from read_parquet('{{ env_var("AIRQ_RAW") }}/weather/*/*.parquet', hive_partitioning = true)
