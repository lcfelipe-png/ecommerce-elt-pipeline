# dbt lineage of `fct_orders`

Generated from `dbt/target/manifest.json` with `python -m ecommerce_elt.lineage fct_orders`:
every model and source `fct_orders` depends on, and every model that depends on it.
Quarantine models branch off the `__checked` models and are not ancestors of the fact.

```mermaid
flowchart LR
    subgraph raw
        n21[raw.customers]
        n22[raw.order_items]
        n23[raw.order_payments]
        n24[raw.order_reviews]
        n25[raw.orders]
        n26[raw.products]
        n27[raw.sellers]
    end
    subgraph staging
        n14[stg_customers]
        n15[stg_order_items]
        n16[stg_order_payments]
        n17[stg_order_reviews]
        n18[stg_orders]
        n19[stg_products]
        n20[stg_sellers]
    end
    subgraph intermediate
        n1[int_customers]
        n2[int_customers__checked]
        n3[int_order_items]
        n4[int_order_items__checked]
        n5[int_order_items__own_rules]
        n6[int_order_payments]
        n7[int_order_payments__checked]
        n8[int_order_reviews]
        n9[int_order_reviews__checked]
        n10[int_orders]
        n11[int_orders__checked]
    end
    subgraph marts
        n0[fct_orders]
        n12[metrics_monthly]
    end
    subgraph audit
        n13[reconciliation]
    end
    n0 --> n12
    n0 --> n13
    n1 --> n0
    n2 --> n1
    n3 --> n0
    n4 --> n3
    n5 --> n4
    n5 --> n11
    n6 --> n0
    n7 --> n6
    n8 --> n0
    n9 --> n8
    n10 --> n0
    n11 --> n4
    n11 --> n7
    n11 --> n9
    n11 --> n10
    n14 --> n2
    n14 --> n11
    n15 --> n5
    n16 --> n7
    n16 --> n11
    n17 --> n9
    n18 --> n5
    n18 --> n7
    n18 --> n9
    n18 --> n11
    n19 --> n5
    n20 --> n5
    n21 --> n0
    n21 --> n14
    n22 --> n0
    n22 --> n15
    n23 --> n0
    n23 --> n16
    n24 --> n0
    n24 --> n17
    n25 --> n0
    n25 --> n18
    n26 --> n19
    n27 --> n20
    style n0 stroke-width:3px
```
