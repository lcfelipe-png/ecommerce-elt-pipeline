-- Rows of products that passed every blocking rule (warnings kept in _warn_rules).
select * exclude (_block_rules)
from {{ ref('int_products__checked') }}
where len(_block_rules) = 0
