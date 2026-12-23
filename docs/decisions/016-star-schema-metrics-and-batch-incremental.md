## Decision 016: Star schema, metric definitions and incremental by batch
**Status:** approved (2026-12-21) · metric definitions are business choices, open to review by the author

**Context:** step E5 delivers the marts. The grain of each table, what counts as a sale and how the facts are updated when a batch is reloaded had to be fixed.

**Decision:**
1. **Grains:** `dim_customer` = person (`customer_unique_id`; Olist creates a new `customer_id` for every order), location from the most recent order; `dim_product`, `dim_seller`, `dim_date`; `fct_orders` = order, `fct_order_items` = item, `fct_payments` = payment installment.
2. **Metrics:** valid sale = status other than `canceled`/`unavailable`; revenue (GMV) = items + freight of valid sales; average ticket = revenue / orders; on time = delivery date ≤ estimated date (comparing dates, not hours); delivery time = calendar days from purchase to delivery; review score = average of the order's reviews. A delivered order without a date is left out of the delivery-time metrics. An invalid state becomes `unknown`; a category without translation keeps its Portuguese name.
3. **Incremental by batch:** a batch with rows (re)loaded after the last build is deleted (pre-hook) and rebuilt whole; batches that did not change are not touched. A change in the `reference` batch (products, sellers...) makes the pipeline run `--full-refresh`, because it affects orders of every day.

**Alternatives:** (a) `incremental_strategy='delete+insert'` with `unique_key=_batch_id`: rejected, if a reloaded batch ends up with no valid rows (all in quarantine), nothing is deleted and the old row stays in the fact; (b) incremental by `order_id` (merge): rejected, same problem for orders that disappear; (c) always a full table: rejected, it does not show incremental loading, which is what clients ask for.

**Consequences:** the tests prove that loading the batches gradually gives exactly the same result as rebuilding everything, including after reloading a changed batch. On Olist, an incremental run with no changes takes almost as long as a full one (~13 s vs ~15 s at the time), because the upstream layers are views; the gain shows up at larger volumes.
