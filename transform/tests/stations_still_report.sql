-- The archive publishes a day 72 hours after it ends. A gap of 8 days means the source stopped.
{{ config(enabled = env_var('AIRQ_CHECK_FRESHNESS', 'true') == 'true') }}
select max(measured_at) as newest_reading
from {{ ref('stg_station_readings') }}
having max(measured_at) < now() - interval 8 day
