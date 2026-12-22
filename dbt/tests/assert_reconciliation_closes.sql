-- Every entity and batch closes: rows read = rejected + quarantined + published, the raw layer
-- holds what the loader says it wrote, and no money appears or disappears (decision 006).
select *
from {{ ref('reconciliation') }}
where status != 'ok'
