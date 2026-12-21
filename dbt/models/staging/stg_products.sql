-- Olist misspells two columns ("lenght"); fixed here.
select
    {{ clean_text('product_id') }} as product_id,
    lower({{ clean_text('product_category_name') }}) as product_category_name,
    {{ parse_integer('product_name_lenght') }} as product_name_length,
    {{ parse_integer('product_description_lenght') }} as product_description_length,
    {{ parse_integer('product_photos_qty') }} as product_photos_qty,
    {{ parse_integer('product_weight_g') }} as product_weight_g,
    {{ parse_integer('product_length_cm') }} as product_length_cm,
    {{ parse_integer('product_height_cm') }} as product_height_cm,
    {{ parse_integer('product_width_cm') }} as product_width_cm,
    {{ parse_errors([
        ['product_name_lenght', parse_integer('product_name_lenght')],
        ['product_description_lenght', parse_integer('product_description_lenght')],
        ['product_photos_qty', parse_integer('product_photos_qty')],
        ['product_weight_g', parse_integer('product_weight_g')],
        ['product_length_cm', parse_integer('product_length_cm')],
        ['product_height_cm', parse_integer('product_height_cm')],
        ['product_width_cm', parse_integer('product_width_cm')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'products') }}
