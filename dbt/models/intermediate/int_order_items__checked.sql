with blocked_orders as (
    select distinct order_id
    from {{ ref('int_orders__checked') }}
    where len(_block_rules) > 0
),

enriched as (
    select
        i.*,
        i.order_id in (select b.order_id from blocked_orders as b) as _order_blocked
    from {{ ref('int_order_items__own_rules') }} as i
)

select
    * exclude (_own_block_rules),
    {{ rule_list('order_items', 'block') }} as _block_rules,
    {{ rule_list('order_items', 'warn') }} as _warn_rules
from enriched
