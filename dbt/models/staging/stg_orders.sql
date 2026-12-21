select
    {{ clean_text('order_id') }} as order_id,
    {{ clean_text('customer_id') }} as customer_id,
    lower({{ clean_text('order_status') }}) as order_status,
    {{ parse_timestamp('order_purchase_timestamp') }} as purchased_at,
    {{ parse_timestamp('order_approved_at') }} as approved_at,
    {{ parse_timestamp('order_delivered_carrier_date') }} as delivered_to_carrier_at,
    {{ parse_timestamp('order_delivered_customer_date') }} as delivered_to_customer_at,
    cast({{ parse_timestamp('order_estimated_delivery_date') }} as date) as estimated_delivery_date,
    {{ parse_errors([
        ['order_purchase_timestamp', parse_timestamp('order_purchase_timestamp')],
        ['order_approved_at', parse_timestamp('order_approved_at')],
        ['order_delivered_carrier_date', parse_timestamp('order_delivered_carrier_date')],
        ['order_delivered_customer_date', parse_timestamp('order_delivered_customer_date')],
        ['order_estimated_delivery_date', parse_timestamp('order_estimated_delivery_date')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'orders') }}
