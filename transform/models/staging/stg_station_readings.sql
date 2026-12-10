-- Every published reading, typed and labelled. Nothing is dropped here, so bad data stays countable.
select
    station_id,
    parameter,
    datetime as measured_at,
    -- The archive stamps the END of each measuring period: the 01:00 reading covers 00:00 to 01:00.
    time_bucket(interval 1 hour, datetime - interval 1 second) as hour_start,
    value,
    case
        when value in (-999, -9999, 985) then 'error_code'
        when value < 0 then 'negative'
        when parameter = 'pm25' and value > {{ var('max_pm25') }} then 'out_of_range'
        else 'ok'
    end as quality
from read_parquet('{{ env_var("AIRQ_RAW") }}/openaq/*/*.parquet', hive_partitioning = true)
