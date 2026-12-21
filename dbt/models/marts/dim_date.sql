-- Calendar covering every purchase, delivery and estimated date in the clean orders.
with bounds as (
    select
        min(cast(purchased_at as date)) as first_day,
        greatest(
            max(cast(purchased_at as date)),
            max(cast(delivered_to_customer_at as date)),
            max(estimated_delivery_date)
        ) as last_day
    from {{ ref('int_orders') }}
),

days as (
    select cast(unnest(generate_series(first_day, last_day, interval 1 day)) as date) as date_day
    from bounds
)

select
    date_day,
    year(date_day) as calendar_year,
    month(date_day) as month_of_year,
    cast(date_trunc('month', date_day) as date) as month_start,
    quarter(date_day) as quarter_of_year,
    isodow(date_day) as iso_day_of_week,
    dayname(date_day) as day_name,
    isodow(date_day) in (6, 7) as is_weekend
from days
