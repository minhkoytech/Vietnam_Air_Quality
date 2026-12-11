-- CAMS forecasts as they were issued, one row per run, city and hour.
select
    run_at,
    city,
    observed_at as hour_start,
    pm2_5 as model_pm25,
    -- Both runs of a UTC date start after midnight in Vietnam, so the next day is the first full one.
    run_at::date + 1 as first_day
from read_parquet('{{ env_var("AIRQ_RAW") }}/cams_forecast/*/*.parquet', hive_partitioning = true)
