-- Rows of order_payments that failed at least one blocking rule, with every rule they failed.
select
    _batch_id,
    _source_file,
    _row_number,
    _load_id,
    _block_rules as rule_ids,
    {{ rule_reasons('_block_rules') }} as reasons,
    * exclude (_batch_id, _source_file, _row_number, _load_id, _block_rules)
from {{ ref('int_order_payments__checked') }}
where len(_block_rules) > 0
