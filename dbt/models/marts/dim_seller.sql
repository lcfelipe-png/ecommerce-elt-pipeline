select
    seller_id,
    seller_zip_code_prefix as zip_code_prefix,
    seller_city as city,
    case when _state_valid then seller_state else 'unknown' end as state
from {{ ref('int_sellers') }}
