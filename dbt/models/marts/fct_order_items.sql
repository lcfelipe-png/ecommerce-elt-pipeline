{{ config(
    materialized='incremental',
    incremental_strategy='append',
    on_schema_change='fail',
    pre_hook="{{ delete_changed_batches() }}",
) }}
-- Grain: one item of an order. Same incremental logic and PII policy as fct_orders.
with items as (
    select * from {{ ref('int_order_items') }}
    {% if is_incremental() %}
        -- the pre-hook deleted the changed batches: rebuild every batch missing from the table
        where _batch_id not in (select distinct t._batch_id from {{ this }} as t)
    {% endif %}
),

final as (
    select
        i.order_id,
        i.order_item_id,
        i.product_id,
        i.seller_id,
        c.customer_unique_id,
        cast(o.purchased_at as date) as purchase_date,
        o.order_status,
        o.order_status not in ('canceled', 'unavailable') as is_valid_sale,
        i.shipping_limit_at,
        i.price,
        i.freight_value,
        i._warn_rules,
        i._batch_id,
        i._load_id,
        {{ source_loaded_at() }} as _source_loaded_at
    from items as i
    inner join {{ ref('int_orders') }} as o on i.order_id = o.order_id
    inner join {{ ref('int_customers') }} as c on o.customer_id = c.customer_id
)

{{ pii_select('final') }}
