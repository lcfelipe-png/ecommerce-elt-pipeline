{#-
    Source-to-target reconciliation per entity and daily batch (decision 006).

    rows_read (by the loader, from the file) = rows_rejected (unreadable, raw._rejected)
                                             + rows_quarantined (failed a blocking rule)
                                             + rows_published (reached the consumption layer)
    and, for money, staging amount = quarantined amount + published amount.
    rows_raw must also equal rows_read - rows_rejected (what the loader says it wrote).
    The test assert_reconciliation_closes fails the build on any row with status 'mismatch'.

    published_in says where a row counts as published: the fact table for order data; the
    clean model for reference data, whose dimensions have another grain (dim_customer = one
    person, several customer_id) or aggregate it (geolocation -> one point per zip prefix).
-#}
{%- set entities = [
    {'name': 'orders', 'published': 'fct_orders', 'count': 'count(*)', 'amount': none},
    {'name': 'order_items', 'published': 'fct_order_items', 'count': 'count(*)',
     'amount': 'price + freight_value'},
    {'name': 'order_payments', 'published': 'fct_payments', 'count': 'count(*)',
     'amount': 'payment_value'},
    {'name': 'order_reviews', 'published': 'fct_orders', 'count': 'sum(reviews)',
     'amount': none},
    {'name': 'customers', 'published': 'int_customers', 'count': 'count(*)', 'amount': none},
    {'name': 'products', 'published': 'int_products', 'count': 'count(*)', 'amount': none},
    {'name': 'sellers', 'published': 'int_sellers', 'count': 'count(*)', 'amount': none},
    {'name': 'geolocation', 'published': 'stg_geolocation', 'count': 'count(*)',
     'amount': none, 'no_quarantine': true},
    {'name': 'product_category_name_translation',
     'published': 'stg_product_category_name_translation', 'count': 'count(*)',
     'amount': none, 'no_quarantine': true},
] -%}

with last_load as (
    -- latest successful load of each file; 'unchanged' and 'failed' attempts change nothing
    select
        table_name as entity,
        batch_id,
        rows_read,
        rows_rejected,
        rows_loaded
    from {{ source('audit', 'load_log') }}
    where status = 'loaded'
    qualify row_number() over (partition by table_name, batch_id order by loaded_at desc) = 1
),

layers as (
    {%- for e in entities %}
        select
            '{{ e.name }}' as entity,
            _batch_id as batch_id,
            'raw' as layer,
            count(*) as row_count,
            null::decimal(18, 2) as amount
        from {{ source('raw', e.name) }}
        group by _batch_id
        union all
        select
            '{{ e.name }}' as entity,
            _batch_id as batch_id,
            'staging' as layer,
            count(*) as row_count,
            {{ 'sum(' ~ e.amount ~ ')' if e.amount else 'null' }}::decimal(18, 2) as amount
        from {{ ref('stg_' ~ e.name) }}
        group by _batch_id
        {%- if not e.no_quarantine %}
            union all
            select
                '{{ e.name }}' as entity,
                _batch_id as batch_id,
                'quarantined' as layer,
                count(*) as row_count,
                {{ 'sum(' ~ e.amount ~ ')' if e.amount else 'null' }}::decimal(18, 2) as amount
            from {{ ref('quarantine_' ~ e.name) }}
            group by _batch_id
        {%- endif %}
        union all
        select
            '{{ e.name }}' as entity,
            _batch_id as batch_id,
            'published' as layer,
            {{ e.count }} as row_count,
            {{ 'sum(' ~ e.amount ~ ')' if e.amount else 'null' }}::decimal(18, 2) as amount
        from {{ ref(e.published) }}
        group by _batch_id
        {%- if not loop.last %}
            union all
        {%- endif %}
    {%- endfor %}
),

by_batch as (
    select
        entity,
        batch_id,
        coalesce(sum(row_count) filter (where layer = 'raw'), 0) as rows_raw,
        coalesce(sum(row_count) filter (where layer = 'quarantined'), 0) as rows_quarantined,
        coalesce(sum(row_count) filter (where layer = 'published'), 0) as rows_published,
        sum(amount) filter (where layer = 'staging') as amount_staging,
        sum(amount) filter (where layer = 'quarantined') as amount_quarantined,
        sum(amount) filter (where layer = 'published') as amount_published
    from layers
    group by entity, batch_id
),

joined as (
    select
        coalesce(l.entity, b.entity) as entity,
        coalesce(l.batch_id, b.batch_id) as batch_id,
        coalesce(l.rows_read, 0) as rows_read,
        coalesce(l.rows_rejected, 0) as rows_rejected,
        coalesce(b.rows_raw, 0) as rows_raw,
        coalesce(b.rows_quarantined, 0) as rows_quarantined,
        coalesce(b.rows_published, 0) as rows_published,
        b.amount_staging,
        -- entities without money keep NULL amounts instead of a misleading 0.00
        case when b.amount_staging is not null then coalesce(b.amount_quarantined, 0) end
            as amount_quarantined,
        case when b.amount_staging is not null then coalesce(b.amount_published, 0) end
            as amount_published
    from last_load as l
    full outer join by_batch as b on l.entity = b.entity and l.batch_id = b.batch_id
),

final as (
    select
        entity,
        batch_id,
        case entity
            {%- for e in entities %}
                when '{{ e.name }}' then '{{ e.published }}'
            {%- endfor %}
        end as published_in,
        rows_read,
        rows_rejected,
        rows_raw,
        rows_quarantined,
        rows_published,
        rows_read - rows_rejected - rows_raw as load_difference,
        rows_read - rows_rejected - rows_quarantined - rows_published as row_difference,
        amount_staging,
        amount_quarantined,
        amount_published,
        amount_staging - amount_quarantined - amount_published as amount_difference
    from joined
)

select
    *,
    case
        when
            load_difference = 0
            and row_difference = 0
            and coalesce(amount_difference, 0) = 0
            then 'ok'
        else 'mismatch'
    end as status
from final
