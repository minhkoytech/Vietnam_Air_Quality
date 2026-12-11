-- How a station compares with the CAMS model lately: 0.5 means it usually reads half as much.
-- One row per station and day a forecast is made, using only days already published that morning.
with forecast_days as (
    select unnest(generate_series(
        (select min(day) from {{ ref('fct_air_daily') }}),
        (select max(first_day) from {{ ref('stg_model_forecast') }}),
        interval 1 day
    ))::date as made_on
)

select
    d.station_id,
    d.city,
    f.made_on,
    count(*) as days_used,
    exp(avg(ln(d.pm25 / d.model_pm25))) as factor,
    avg(d.pm25) as recent_pm25
from forecast_days as f
inner join {{ ref('fct_air_daily') }} as d
    on d.day between f.made_on - {{ var('publication_delay_days') + var('factor_days') - 1 }}
        and f.made_on - {{ var('publication_delay_days') }}
where d.pm25 > 0 and d.model_pm25 > 0
group by d.station_id, d.city, f.made_on
having count(*) >= {{ var('min_factor_days') }}
