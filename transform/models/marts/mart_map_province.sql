-- The map: one row per province and day. A province is the mean of the cells it lies in, each counted by
-- the part of the province inside it, because a province can cover many cells or only a corner of one.
select
    c.province_id,
    m.day,
    sum(c.share * m.model_pm25) / sum(c.share) as model_pm25,
    sum(c.share * m.temperature_max_c) / sum(c.share) as temperature_max_c,
    sum(c.share * m.rain_mm) / sum(c.share) as rain_mm,
    sum(c.share * m.wind_ms) / sum(c.share) as wind_ms
from {{ ref('province_cells') }} as c
inner join {{ ref('mart_map') }} as m on m.point_id = c.point_id
group by c.province_id, m.day
