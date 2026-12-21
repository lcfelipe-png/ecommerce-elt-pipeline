-- Item rules that only need the item and its references (first pass; the order-level
-- cascade is applied in int_order_items__checked).
with enriched as (
    select
        i.*,
        row_number() over (
            partition by i.order_id, i.order_item_id order by i._batch_id, i._row_number
        ) as _dup_rank,
        exists(
            select 1 from {{ ref('stg_orders') }} as o
            where o.order_id = i.order_id
        ) as _order_exists,
        exists(
            select 1 from {{ ref('stg_products') }} as p
            where p.product_id = i.product_id
        ) as _product_exists,
        exists(
            select 1 from {{ ref('stg_sellers') }} as s
            where s.seller_id = i.seller_id
        ) as _seller_exists
    from {{ ref('stg_order_items') }} as i
)

select
    *,
    {{ rule_list('order_items', 'block', only=[
        'ITEM_KEY_DUPLICATE', 'ITEM_PARSE_ERROR', 'ITEM_ORDER_ORPHAN', 'ITEM_PRODUCT_ORPHAN',
        'ITEM_SELLER_ORPHAN', 'ITEM_PRICE_NEGATIVE', 'ITEM_FREIGHT_NEGATIVE']) }} as _own_block_rules
from enriched
