select
    lower({{ clean_text('product_category_name') }}) as product_category_name,
    lower({{ clean_text('product_category_name_english') }}) as product_category_name_english,
    {{ lineage_columns() }}
from {{ source('raw', 'product_category_name_translation') }}
