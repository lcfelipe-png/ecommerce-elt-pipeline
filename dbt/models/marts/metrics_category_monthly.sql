-- Revenue per purchase month and product category (items + freight of valid sales).
select
    d.month_start as purchase_month,
    p.category,
    count(distinct f.order_id) as orders,
    count(*) as items,
    sum(f.price) as items_value,
    sum(f.price + f.freight_value) as revenue
from {{ ref('fct_order_items') }} as f
inner join {{ ref('dim_date') }} as d on f.purchase_date = d.date_day
inner join {{ ref('dim_product') }} as p on f.product_id = p.product_id
where f.is_valid_sale
group by d.month_start, p.category
