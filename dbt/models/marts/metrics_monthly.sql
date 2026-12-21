-- Business KPIs per purchase month and customer state (definitions: decision 016).
--   orders          valid sales (status not canceled/unavailable)
--   revenue         items + freight of valid sales (GMV)
--   avg_ticket      revenue / orders
--   on_time_rate    delivered on or before the estimated date / delivered with a date
--   avg_delivery_days  days from purchase to delivery, delivered orders with a date
--   avg_review_score   mean review score of valid sales that have a review
select
    d.month_start as purchase_month,
    c.state as customer_state,
    count(*) as orders,
    sum(f.order_value) as revenue,
    round(sum(f.order_value) / count(*), 2) as avg_ticket,
    count(*) filter (where f.is_delivered) as delivered_orders,
    round(avg(case when f.is_on_time then 1.0 else 0.0 end) filter (where f.is_delivered), 4)
        as on_time_rate,
    round(avg(f.delivery_days) filter (where f.is_delivered), 2) as avg_delivery_days,
    round(avg(f.review_score), 2) as avg_review_score
from {{ ref('fct_orders') }} as f
inner join {{ ref('dim_date') }} as d on f.purchase_date = d.date_day
inner join {{ ref('dim_customer') }} as c on f.customer_unique_id = c.customer_unique_id
where f.is_valid_sale
group by d.month_start, c.state
