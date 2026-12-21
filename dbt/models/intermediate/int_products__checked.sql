with enriched as (
    select
        p.*,
        row_number()
            over (partition by p.product_id order by p._batch_id, p._row_number)
            as _dup_rank,
        exists(
            select 1 from {{ ref('stg_product_category_name_translation') }} as t
            where t.product_category_name = p.product_category_name
        ) as _category_translated
    from {{ ref('stg_products') }} as p
)

select
    *,
    {{ rule_list('products', 'block') }} as _block_rules,
    {{ rule_list('products', 'warn') }} as _warn_rules
from enriched
