select
    {{ clean_text('customer_id') }} as customer_id,
    {{ clean_text('customer_unique_id') }} as customer_unique_id,
    {{ clean_zip_prefix('customer_zip_code_prefix') }} as customer_zip_code_prefix,
    {{ clean_city('customer_city') }} as customer_city,
    {{ clean_state('customer_state') }} as customer_state,
    {{ parse_errors([
        ['customer_zip_code_prefix', clean_zip_prefix('customer_zip_code_prefix')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'customers') }}
