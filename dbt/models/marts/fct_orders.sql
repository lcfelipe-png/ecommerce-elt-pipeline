{{ config(
    materialized='incremental',
    incremental_strategy='append',
    on_schema_change='fail',
    pre_hook="{{ delete_changed_batches() }}",
) }}
-- Grain: one order. Incremental by batch (see macros/incremental_batches.sql): a batch
-- with rows (re)loaded since the last build is deleted and rebuilt whole, so a reload never
-- leaves stale rows. A reference-batch change needs --full-refresh (the pipeline does it).
-- PII is masked by the YAML policy (macros/pii.sql): ids hashed, review text dropped.
with orders as (
    select * from {{ ref('int_orders') }}
    {% if is_incremental() %}
        -- the pre-hook deleted the changed batches: rebuild every batch missing from the table
        where _batch_id not in (select distinct t._batch_id from {{ this }} as t)
    {% endif %}
),

items as (
    select
        order_id,
        count(*) as items,
        sum(price) as items_value,
        sum(freight_value) as freight_value
    from {{ ref('int_order_items') }}
    group by order_id
),

payments as (
    select
        order_id,
        sum(payment_value) as payment_value
    from {{ ref('int_order_payments') }}
    group by order_id
),

reviews as (
    select
        order_id,
        avg(review_score) as review_score,
        count(*) as reviews,
        -- free text can hold names, phones, addresses: only its presence and size go on
        arg_max(review_comment_message, review_created_at) as review_comment_message
    from {{ ref('int_order_reviews') }}
    group by order_id
),

final as (
    select
        o.order_id,
        c.customer_unique_id,
        o.customer_id,
        cast(o.purchased_at as date) as purchase_date,
        o.order_status,
        o.purchased_at,
        o.approved_at,
        o.delivered_to_carrier_at,
        o.delivered_to_customer_at,
        o.estimated_delivery_date,
        coalesce(i.items, 0) as items,
        coalesce(i.items_value, 0) as items_value,
        coalesce(i.freight_value, 0) as freight_value,
        coalesce(i.items_value, 0) + coalesce(i.freight_value, 0) as order_value,
        coalesce(p.payment_value, 0) as payment_value,
        r.review_score,
        coalesce(r.reviews, 0) as reviews,
        r.review_comment_message,
        coalesce(r.review_comment_message is not null, false) as has_review_comment,
        coalesce(length(r.review_comment_message), 0) as review_comment_length,
        o.order_status not in ('canceled', 'unavailable') as is_valid_sale,
        o.delivered_to_customer_at is not null as is_delivered,
        date_diff('day', o.purchased_at, o.delivered_to_customer_at) as delivery_days,
        case
            when o.delivered_to_customer_at is not null
                then cast(o.delivered_to_customer_at as date) <= o.estimated_delivery_date
        end as is_on_time,
        o._warn_rules,
        o._batch_id,
        o._load_id,
        {{ source_loaded_at() }} as _source_loaded_at
    from orders as o
    inner join {{ ref('int_customers') }} as c on o.customer_id = c.customer_id
    left join items as i on o.order_id = i.order_id
    left join payments as p on o.order_id = p.order_id
    left join reviews as r on o.order_id = r.order_id
)

{{ pii_select('final') }}
