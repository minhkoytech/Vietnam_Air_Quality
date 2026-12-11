-- One row per run. The newest one is the run that builds this table, so its last steps are still missing.
select
    run_started_at,
    any_value(trigger) as trigger,
    any_value(planned_at) as planned_at,
    date_diff('minute', any_value(planned_at), run_started_at) / 60.0 as hours_late,
    sum(seconds) as seconds,
    sum(files) as files,
    string_agg(step, ', ' order by step_started_at) filter (not ok) as failed_steps
from {{ ref('stg_run_log') }}
group by run_started_at
