-- Rows of order_payments that passed every blocking rule (warnings kept in _warn_rules).
select * exclude (_block_rules)
from {{ ref('int_order_payments__checked') }}
where len(_block_rules) = 0
