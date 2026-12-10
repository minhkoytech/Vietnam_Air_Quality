-- Does a station move with its neighbours? A broken sensor can keep sending plausible numbers, so
-- each station-month is compared, hour by hour, with the median of the other stations in the city.
with good as (
    select h.station_id, s.city, h.hour_start, h.pm25
    from {{ ref('int_station_hourly') }} as h
    inner join {{ ref('stations') }} as s using (station_id)
    where h.quality = 'ok'
),

peers as (
    select
        a.station_id,
        a.hour_start,
        any_value(a.pm25) as pm25,
        median(b.pm25) as peer_pm25
    from good as a
    inner join good as b
        on a.city = b.city and a.hour_start = b.hour_start and a.station_id <> b.station_id
    group by a.station_id, a.hour_start
    having count(*) >= 2
),

compared as (
    select
        station_id,
        date_trunc('month', hour_start)::date as month,
        count(*) as compared_hours,
        median(pm25) / nullif(median(peer_pm25), 0) as level_vs_peers,
        corr(pm25, peer_pm25) as peer_correlation
    from peers
    group by station_id, month
),

reported as (
    select
        station_id,
        date_trunc('month', hour_start)::date as month,
        count(*) as reported_hours,
        count(*) filter (quality = 'ok') as good_hours
    from {{ ref('int_station_hourly') }}
    group by station_id, month
)

select
    r.station_id,
    r.month,
    r.reported_hours,
    r.good_hours,
    c.compared_hours,
    c.level_vs_peers,
    c.peer_correlation,
    case
        when coalesce(c.compared_hours, 0) < 100 then 'not_compared'
        when c.peer_correlation < {{ var('min_peer_correlation') }} then 'rejected'
        when c.level_vs_peers > {{ var('max_peer_ratio') }} then 'rejected'
        when c.level_vs_peers < 1.0 / {{ var('max_peer_ratio') }} then 'rejected'
        else 'accepted'
    end as peer_check
from reported as r
left join compared as c using (station_id, month)
