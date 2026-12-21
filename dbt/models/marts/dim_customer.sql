-- One row per person (customer_unique_id). Olist creates a new customer_id for every order,
-- so location attributes come from the person's most recent order.
with customers_with_orders as (
    select
        c.customer_unique_id,
        c.customer_zip_code_prefix,
        c.customer_city,
        case when c._state_valid then c.customer_state end as customer_state,
        o.purchased_at
    from {{ ref('int_customers') }} as c
    inner join {{ ref('int_orders') }} as o on c.customer_id = o.customer_id
)

select
    customer_unique_id,
    arg_max(customer_zip_code_prefix, purchased_at) as zip_code_prefix,
    arg_max(customer_city, purchased_at) as city,
    coalesce(arg_max(customer_state, purchased_at), 'unknown') as state,
    min(purchased_at) as first_purchased_at,
    max(purchased_at) as last_purchased_at,
    count(*) as orders
from customers_with_orders
group by customer_unique_id
