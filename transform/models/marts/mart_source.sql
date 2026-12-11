-- How old is each source? Stations and forecasts carry their own time. The others are loaded again on every
-- run and always reach today, so for them it is the last time loading worked.
with own_time as (
    select 'stations' as source, max(measured_at) as newest_at from {{ ref('stg_station_readings') }}
    union all
    select 'forecast' as source, max(run_at) as newest_at from {{ ref('stg_model_forecast') }}
),

loads as (
    select
        step as source,
        max(step_started_at) filter (ok) as last_loaded_at
    from {{ ref('stg_run_log') }}
    group by step
)

select
    s.source,
    coalesce(o.newest_at, l.last_loaded_at) as newest_at,
    l.last_loaded_at,
    s.max_age_hours,
    coalesce(now() - coalesce(o.newest_at, l.last_loaded_at) > to_hours(s.max_age_hours), true) as is_late
from {{ ref('sources') }} as s
left join own_time as o on o.source = s.source
left join loads as l on l.source = s.source
