-- One row per step of every run. A run that was cut off can leave half a line, which is skipped.
select *
from read_json(
    '{{ env_var("AIRQ_RAW") }}/run_log.jsonl',
    format = 'newline_delimited',
    ignore_errors = true,
    columns = {
        run_started_at: 'TIMESTAMPTZ', trigger: 'VARCHAR', planned_at: 'TIMESTAMPTZ', step: 'VARCHAR',
        step_started_at: 'TIMESTAMPTZ', seconds: 'DOUBLE', ok: 'BOOLEAN', files: 'INTEGER', error: 'VARCHAR'
    }
)
where run_started_at is not null
