-- Rows hit by each rule (block and warn), per entity: the numbers behind the data health page.
{% set entities = ['orders', 'order_items', 'order_payments', 'order_reviews', 'customers',
                   'sellers', 'products'] %}
with hits as (
    {% for e in entities %}
        select unnest(list_concat(_block_rules, _warn_rules)) as rule_id
        from {{ ref('int_' ~ e ~ '__checked') }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

counts as (
    select
        rule_id,
        count(*) as rows_hit
    from hits
    group by rule_id
)

select
    r.rule_id,
    r.entity,
    r.severity,
    r.description,
    coalesce(c.rows_hit, 0) as rows_hit
from {{ ref('quality_rules') }} as r
left join counts as c on r.rule_id = c.rule_id
order by r.entity, r.severity, r.rule_id
