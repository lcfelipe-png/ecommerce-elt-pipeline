-- The marts neither lose nor invent rows or money relative to the clean intermediate models,
-- and the metrics add up to the facts.
with checks as (
    select
        'orders' as check_name,
        (select count(*) from {{ ref('int_orders') }}) as expected,
        (select count(*) from {{ ref('fct_orders') }}) as actual
    union all
    select
        'items' as check_name,
        (select count(*) from {{ ref('int_order_items') }}) as expected,
        (select count(*) from {{ ref('fct_order_items') }}) as actual
    union all
    select
        'payments' as check_name,
        (select count(*) from {{ ref('int_order_payments') }}) as expected,
        (select count(*) from {{ ref('fct_payments') }}) as actual
    union all
    select
        'item value' as check_name,
        (select sum(price + freight_value) from {{ ref('int_order_items') }}) as expected,
        (select sum(order_value) from {{ ref('fct_orders') }}) as actual
    union all
    select
        'payment value' as check_name,
        (select sum(payment_value) from {{ ref('int_order_payments') }}) as expected,
        (select sum(payment_value) from {{ ref('fct_orders') }}) as actual
    union all
    select
        'revenue by state = revenue by category' as check_name,
        (select sum(revenue) from {{ ref('metrics_monthly') }}) as expected,
        (select sum(revenue) from {{ ref('metrics_category_monthly') }}) as actual
    union all
    select
        'metrics revenue = valid sales' as check_name,
        (
            select sum(order_value) from {{ ref('fct_orders') }}
            where is_valid_sale
        ) as expected,
        (select sum(revenue) from {{ ref('metrics_monthly') }}) as actual
)

select *
from checks
where expected is distinct from actual
