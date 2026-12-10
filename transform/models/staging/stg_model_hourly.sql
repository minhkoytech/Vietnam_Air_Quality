select
    city,
    observed_at as hour_start,
    pm2_5 as model_pm25
from read_parquet('{{ env_var("AIRQ_RAW") }}/cams/*/*.parquet', hive_partitioning = true)
where pm2_5 is not null
