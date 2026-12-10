-- Bad readings are labelled, never dropped: every station hour in the archive reaches the marts.
with published as (
    select count(distinct (station_id, hour_start)) as station_hours
    from {{ ref('stg_station_readings') }}
    where parameter = 'pm25'
),

counted as (
    select sum(reported_hours) as station_hours from {{ ref('dim_station') }}
)

select published.station_hours as published, counted.station_hours as counted
from published
cross join counted
where published.station_hours <> counted.station_hours
