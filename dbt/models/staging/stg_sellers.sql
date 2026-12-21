select
    {{ clean_text('seller_id') }} as seller_id,
    {{ clean_zip_prefix('seller_zip_code_prefix') }} as seller_zip_code_prefix,
    {{ clean_city('seller_city') }} as seller_city,
    {{ clean_state('seller_state') }} as seller_state,
    {{ parse_errors([
        ['seller_zip_code_prefix', clean_zip_prefix('seller_zip_code_prefix')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'sellers') }}
