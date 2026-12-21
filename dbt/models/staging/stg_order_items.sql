select
    {{ clean_text('order_id') }} as order_id,
    {{ parse_integer('order_item_id') }} as order_item_id,
    {{ clean_text('product_id') }} as product_id,
    {{ clean_text('seller_id') }} as seller_id,
    {{ parse_timestamp('shipping_limit_date') }} as shipping_limit_at,
    {{ parse_decimal('price') }} as price,
    {{ parse_decimal('freight_value') }} as freight_value,
    {{ parse_errors([
        ['order_item_id', parse_integer('order_item_id')],
        ['shipping_limit_date', parse_timestamp('shipping_limit_date')],
        ['price', parse_decimal('price')],
        ['freight_value', parse_decimal('freight_value')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'order_items') }}
