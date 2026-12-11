-- The shares of a province must cover all of it. Returns the provinces where they do not.
select p.province_id, sum(c.share) as covered
from {{ ref('provinces') }} as p
left join {{ ref('province_cells') }} as c on c.province_id = p.province_id
group by p.province_id
having coalesce(sum(c.share), 0) not between 0.99 and 1.01
