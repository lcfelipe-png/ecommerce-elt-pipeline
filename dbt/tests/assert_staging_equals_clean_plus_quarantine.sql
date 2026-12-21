-- Nothing disappears between staging and the clean flow: for every entity,
-- staging rows = clean rows + quarantined rows, and no row is in both.
{% set entities = ['orders', 'order_items', 'order_payments', 'order_reviews', 'customers',
                   'sellers', 'products'] %}
with counts as (
    {% for e in entities %}
        select
            '{{ e }}' as entity,
            (select count(*) from {{ ref('stg_' ~ e) }}) as staging_rows,
            (select count(*) from {{ ref('int_' ~ e) }}) as clean_rows,
            (select count(*) from {{ ref('quarantine_' ~ e) }}) as quarantined_rows,
            (
                select count(*) from {{ ref('int_' ~ e) }} as c
                inner join {{ ref('quarantine_' ~ e) }} as q
                    on c._batch_id = q._batch_id and c._row_number = q._row_number
            ) as rows_in_both
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select *
from counts
where staging_rows != clean_rows + quarantined_rows or rows_in_both > 0
