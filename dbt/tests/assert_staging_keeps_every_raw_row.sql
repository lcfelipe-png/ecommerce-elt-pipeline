-- Staging must not drop or duplicate rows: every raw table and its stg_ model have the same
-- row count. Returns one row per table that does not match (test fails on any row).
{% set tables = ['orders', 'order_items', 'order_payments', 'order_reviews', 'customers',
                 'products', 'sellers', 'geolocation', 'product_category_name_translation'] %}
with counts as (
    {% for t in tables %}
        select
            '{{ t }}' as table_name,
            (select count(*) from {{ source('raw', t) }}) as raw_rows,
            (select count(*) from {{ ref('stg_' ~ t) }}) as staging_rows
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select *
from counts
where raw_rows != staging_rows
