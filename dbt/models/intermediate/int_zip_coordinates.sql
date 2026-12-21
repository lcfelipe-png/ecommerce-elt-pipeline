-- One point per 5-digit zip prefix: the median of its geolocation rows inside Brazil's
-- bounding box (the raw file has points in Europe and duplicates; the median ignores both).
select
    zip_code_prefix,
    median(latitude) as latitude,
    median(longitude) as longitude
from {{ ref('stg_geolocation') }}
where
    zip_code_prefix is not null
    and latitude between -34 and 6
    and longitude between -74 and -34
group by zip_code_prefix
