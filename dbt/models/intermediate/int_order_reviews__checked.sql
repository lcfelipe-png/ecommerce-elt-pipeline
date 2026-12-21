with enriched as (
    select
        r.*,
        row_number() over (
            partition by r.review_id, r.order_id order by r._batch_id, r._row_number
        ) as _dup_rank,
        count(distinct r.order_id) over (partition by r.review_id) as _orders_per_review,
        exists(
            select 1 from {{ ref('stg_orders') }} as o
            where o.order_id = r.order_id
        ) as _order_exists,
        r.order_id in (
            select o.order_id
            from {{ ref('int_orders__checked') }} as o
            where len(o._block_rules) > 0
        ) as _order_blocked
    from {{ ref('stg_order_reviews') }} as r
)

select
    *,
    {{ rule_list('order_reviews', 'block') }} as _block_rules,
    {{ rule_list('order_reviews', 'warn') }} as _warn_rules
from enriched
