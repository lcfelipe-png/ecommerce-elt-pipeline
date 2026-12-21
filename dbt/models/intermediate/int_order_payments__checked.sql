with enriched as (
    select
        p.*,
        row_number() over (
            partition by p.order_id, p.payment_sequential order by p._batch_id, p._row_number
        ) as _dup_rank,
        exists(
            select 1 from {{ ref('stg_orders') }} as o
            where o.order_id = p.order_id
        ) as _order_exists,
        p.order_id in (
            select o.order_id
            from {{ ref('int_orders__checked') }} as o
            where len(o._block_rules) > 0
        ) as _order_blocked
    from {{ ref('stg_order_payments') }} as p
)

select
    *,
    {{ rule_list('order_payments', 'block') }} as _block_rules,
    {{ rule_list('order_payments', 'warn') }} as _warn_rules
from enriched
