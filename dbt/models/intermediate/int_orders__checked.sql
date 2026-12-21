with items as (
    select
        order_id,
        count(*) as item_rows,
        count(*) filter (where len(_own_block_rules) > 0) as items_blocked,
        sum(price + freight_value) as item_total
    from {{ ref('int_order_items__own_rules') }}
    group by order_id
),

payments as (
    select
        order_id,
        count(*) as payment_rows,
        sum(payment_value) as payment_total
    from {{ ref('stg_order_payments') }}
    group by order_id
),

enriched as (
    select
        o.*,
        row_number()
            over (partition by o.order_id order by o._batch_id, o._row_number)
            as _dup_rank,
        exists(
            select 1 from {{ ref('stg_customers') }} as c
            where c.customer_id = o.customer_id
        ) as _customer_exists,
        coalesce(i.item_rows, 0) as _item_rows,
        coalesce(i.items_blocked, 0) as _items_blocked,
        i.item_total as _item_total,
        coalesce(p.payment_rows, 0) as _payment_rows,
        p.payment_total as _payment_total
    from {{ ref('stg_orders') }} as o
    left join items as i on o.order_id = i.order_id
    left join payments as p on o.order_id = p.order_id
)

select
    *,
    {{ rule_list('orders', 'block') }} as _block_rules,
    {{ rule_list('orders', 'warn') }} as _warn_rules
from enriched
