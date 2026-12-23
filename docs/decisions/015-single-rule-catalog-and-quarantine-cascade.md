## Decision 015: Single rule catalog, block/warn severity and quarantine cascade
**Status:** approved (2026-12-21) · severity choices are business choices, open to review by the author

**Context:** decision 004 defined quarantine by blocking rule. It remained to say where the rules live, how a row with several failures is recorded, and what happens to the items, payments and reviews of a quarantined order.

**Decision:**
1. All rules live in a single macro (`macros/quality_rules.sql`): id, entity, severity, description and SQL condition. The `int_*__checked` models evaluate them, `quarantine_*` explains (`rule_ids` + `reasons`), `quality_rules` and `quality_rule_results` publish the catalog and the counts.
2. `block` takes the row out of the clean flow; `warn` keeps the row and records it in `_warn_rules`. A row with 2 failures = 1 quarantine row with 2 reasons.
3. Cascade: an order with any quarantined item goes to quarantine (a partial order distorts revenue); items, payments and reviews of a quarantined order go with it. A problem with the review alone does not take the order down.
4. Severities chosen: warnings for what is plausible in the business and appears in real Olist data (delivered order without a date, order without items, payment ≠ items + freight, shared review_id, product without category or translation, invalid customer/seller state, zero price); blocking for what makes the row wrong (duplicate key, orphan, unknown status/type, negative value, delivery before purchase, unreadable value).
5. Duplicates: the first occurrence stays (oldest batch, lowest row number); the following ones go to quarantine.

**Alternatives:** (a) rules spread as dbt tests with `store_failures`: rejected, they do not take the row out of the flow and give no standard reason; (b) rule table in a seed CSV: rejected, the SQL condition must exist at compile time, and the seed only exists after `dbt seed`; (c) no cascade: rejected, the marts' integrity tests would break and the revenue of partial orders would be wrong.

**Consequences:** changing a rule means editing one line in one file; the intermediate `error` tests ensure no blocking rule is missing (if one is, the build stops). Reusable in another project by copying the two macros.
