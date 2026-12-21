select
    p.product_id,
    p.product_category_name as category_pt,
    t.product_category_name_english as category_en,
    -- reporting label: English when translated, Portuguese otherwise, 'unknown' when empty
    coalesce(t.product_category_name_english, p.product_category_name, 'unknown') as category,
    p.product_weight_g as weight_g,
    p.product_length_cm as length_cm,
    p.product_height_cm as height_cm,
    p.product_width_cm as width_cm,
    p.product_photos_qty as photos
from {{ ref('int_products') }} as p
left join {{ ref('stg_product_category_name_translation') }} as t
    on p.product_category_name = t.product_category_name
