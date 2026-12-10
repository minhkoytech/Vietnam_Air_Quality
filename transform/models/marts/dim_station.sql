select
    s.station_id,
    s.station_name,
    s.city,
    s.network,
    s.latitude,
    s.longitude,
    min(m.month) as first_month,
    max(m.month) as last_month,
    sum(m.reported_hours) as reported_hours,
    sum(m.good_hours) filter (m.peer_check <> 'rejected') as used_hours,
    count(*) filter (m.peer_check = 'rejected') as rejected_months
from {{ ref('stations') }} as s
inner join {{ ref('int_station_month') }} as m using (station_id)
group by all
