-- Sellers are companies, so seller_id stays as is; their location is masked like the
-- customer's so a small seller's address can't be pinned down.
with final as (
    select
        s.seller_id,
        s.seller_zip_code_prefix as zip_code_prefix,
        s.seller_city as city,
        case when s._state_valid then s.seller_state else 'unknown' end as state,
        z.latitude,
        z.longitude
    from {{ ref('int_sellers') }} as s
    left join {{ ref('int_zip_coordinates') }} as z
        on s.seller_zip_code_prefix = z.zip_code_prefix
)

{{ pii_select('final') }}
