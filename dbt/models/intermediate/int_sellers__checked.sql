with enriched as (
    select
        s.*,
        row_number()
            over (partition by s.seller_id order by s._batch_id, s._row_number)
            as _dup_rank,
        coalesce(list_contains({{ states_list() }}, s.seller_state), false) as _state_valid
    from {{ ref('stg_sellers') }} as s
)

select
    *,
    {{ rule_list('sellers', 'block') }} as _block_rules,
    {{ rule_list('sellers', 'warn') }} as _warn_rules
from enriched
