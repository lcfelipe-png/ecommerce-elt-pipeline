## Decision 017: Reconciliation per batch with three accounts, and the definition of "published"
**Status:** approved (2026-12-23) · supersedes 006

**Context:** decision 006 set "rows read = marts + quarantine + rejected; a difference ≠ 0 fails the build". The implementation raised two points it did not settle: (1) products, sellers, customers, zip codes and translations have no fact with the same grain (`dim_customer` is a person with several `customer_id`s; geolocation becomes one point per zip prefix), so "marts" cannot be their destination; (2) counting rows does not catch a lost cent.

**Decision:** `audit.reconciliation`, one row per entity (the 9 tables) and daily batch, with three accounts; the `assert_reconciliation_closes` test fails the build if any of them does not close:
1. **Load:** rows read − rejected = rows in raw (what the loader says it wrote is there). Uses the latest successful load of each file in `audit.load_log`.
2. **Rows:** read = rejected + quarantined + published. Published = the fact table for order data (`fct_orders`, `fct_order_items`, `fct_payments`; reviews = sum of `fct_orders.reviews`); the clean model (`int_*` or `stg_*`) for reference data. The `published_in` column says which.
3. **Money:** staging amount = quarantined amount + published amount (items = price + freight; payments = amount paid). Entities without money keep a null amount, not 0.

**Alternatives:** (a) keep decision 006 literally, with dimensions as the destination: rejected, the grains do not match and the account would never close without tricks; (b) row counts only: rejected, they do not catch lost money; (c) reconcile only the grand total: rejected, it does not point to the batch with the problem.

**Consequences:** every new rule, filter or fact has to enter one of the three accounts. The Olist build takes ~8 s longer (the table rereads the layers, including 1 million geolocation rows). The table feeds the data health page (E7) and the E6b report.
