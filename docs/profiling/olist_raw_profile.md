# Raw data profile: Olist

Generated 2026-12-21 by `python -m ecommerce_elt.profiling` from `olist/`. All columns read as text; nothing was cleaned.

## Tables

| Table | Rows | Header matches catalog | Duplicate keys | Columns with nulls |
|---|---:|:---:|---:|---|
| orders | 99,441 | yes | 0 | order_approved_at (160), order_delivered_carrier_date (1,783), order_delivered_customer_date (2,965) |
| order_items | 112,650 | yes | 0 | none |
| order_payments | 103,886 | yes | 0 | none |
| order_reviews | 99,224 | yes | 0 | review_comment_title (87,656), review_comment_message (58,247) |
| customers | 99,441 | yes | 0 | none |
| products | 32,951 | yes | 0 | product_category_name (610), product_name_lenght (610), product_description_lenght (610), product_photos_qty (610), product_weight_g (2), product_length_cm (2), product_height_cm (2), product_width_cm (2) |
| sellers | 3,095 | yes | 0 | none |
| geolocation | 1,000,163 | yes | n/a (no key) | none |
| product_category_name_translation | 71 | yes | 0 | none |
| **total** | **1,550,922** | | | |

## Quality checks

| Check | Table | What it counts | Count |
|---|---|---|---:|
| `invalid_status` | orders | order_status outside the documented Olist values | 0 |
| `delivered_without_date` | orders | status 'delivered' but no customer delivery date | 8 |
| `delivered_before_purchase` | orders | customer delivery date earlier than purchase | 0 |
| `non_iso_timestamp` | orders | purchase timestamp not in 'YYYY-MM-DD hh:mm:ss' | 0 |
| `orphan_customer` | orders | customer_id not found in customers | 0 |
| `orphan_order_item` | order_items | order_id not found in orders | 0 |
| `orphan_product` | order_items | product_id not found in products | 0 |
| `orphan_seller` | order_items | seller_id not found in sellers | 0 |
| `negative_price` | order_items | price below zero | 0 |
| `malformed_decimal` | order_items | price or freight present but not a valid number | 0 |
| `payment_mismatch` | order_payments | orders whose payments differ from items + freight by more than 0.01 | 380 |
| `order_without_items` | orders | orders with no row in order_items | 775 |
| `order_without_payment` | orders | orders with no row in order_payments | 1 |
| `orphan_payment` | order_payments | order_id not found in orders | 0 |
| `review_score_out_of_range` | order_reviews | review_score not an integer 1 to 5 | 0 |
| `duplicate_review` | order_reviews | extra rows with the same (review_id, order_id) | 0 |
| `review_id_reused` | order_reviews | review_id shared by more than one order | 789 |
| `orphan_review` | order_reviews | order_id not found in orders | 0 |
| `invalid_state` | customers | customer_state not a Brazilian UF | 0 |
| `category_without_translation` | products | product_category_name not found in the translation table | 13 |
| `product_without_category` | products | product_category_name is empty | 610 |
| `geolocation_exact_duplicates` | geolocation | rows repeated in every column | 261,831 |
