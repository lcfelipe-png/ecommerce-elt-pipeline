select
    {{ clean_text('order_id') }} as order_id,
    {{ parse_integer('payment_sequential') }} as payment_sequential,
    lower({{ clean_text('payment_type') }}) as payment_type,
    {{ parse_integer('payment_installments') }} as payment_installments,
    {{ parse_decimal('payment_value') }} as payment_value,
    {{ parse_errors([
        ['payment_sequential', parse_integer('payment_sequential')],
        ['payment_installments', parse_integer('payment_installments')],
        ['payment_value', parse_decimal('payment_value')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'order_payments') }}
