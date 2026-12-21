{{ config(
    materialized='incremental',
    incremental_strategy='append',
    on_schema_change='fail',
    pre_hook="{{ delete_changed_batches() }}",
) }}
-- Grain: one payment line of an order (an order can be paid in several parts).
with payments as (
    select * from {{ ref('int_order_payments') }}
    {% if is_incremental() %}
        -- the pre-hook deleted the changed batches: rebuild every batch missing from the table
        where _batch_id not in (select distinct t._batch_id from {{ this }} as t)
    {% endif %}
)

select
    p.order_id,
    p.payment_sequential,
    p.payment_type,
    p.payment_installments,
    p.payment_value,
    cast(o.purchased_at as date) as purchase_date,
    p._batch_id,
    p._load_id,
    {{ source_loaded_at() }} as _source_loaded_at
from payments as p
inner join {{ ref('int_orders') }} as o on p.order_id = o.order_id
