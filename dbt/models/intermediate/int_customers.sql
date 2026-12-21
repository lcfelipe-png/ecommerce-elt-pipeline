-- Rows of customers that passed every blocking rule (warnings kept in _warn_rules).
select * exclude (_block_rules)
from {{ ref('int_customers__checked') }}
where len(_block_rules) = 0
