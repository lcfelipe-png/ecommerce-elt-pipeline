with enriched as (
    select
        c.*,
        row_number()
            over (partition by c.customer_id order by c._batch_id, c._row_number)
            as _dup_rank,
        coalesce(list_contains({{ states_list() }}, c.customer_state), false) as _state_valid
    from {{ ref('stg_customers') }} as c
)

select
    *,
    {{ rule_list('customers', 'block') }} as _block_rules,
    {{ rule_list('customers', 'warn') }} as _warn_rules
from enriched
