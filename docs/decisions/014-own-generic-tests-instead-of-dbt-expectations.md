## Decision 014: Own generic tests instead of the dbt_expectations package
**Status:** approved (2026-12-21) · changes the "Quality" line of the plan's stack

**Context:** the plan called for `dbt_expectations` for ranges, regex and dates. The package is downloaded from the dbt Hub (blocked in the build environment) and depends on another package (`dbt_date`). In step E3, the checks needed fit in simple macros.

**Decision:** own parsing macros (`parse_decimal`, `parse_timestamp`, `parse_integer`, `clean_*`) that record in `_parse_errors` every column that had a value and did not convert, plus an `empty_list` generic test. Native dbt tests (not_null, unique, accepted_values, relationships) cover the rest. Severity: `error` only for structural problems (null key); content issues are `warn` and go to quarantine in step E4.

**Alternatives:** `dbt_expectations` from Git: rejected, `dbt deps` would still fetch `dbt_date` from the Hub; and it would be one more external dependency for anyone who clones the repo.

**Consequences:** zero external dbt packages (`dbt deps` is not needed); the macros are tested one by one with `dbt show --inline`. If a client already uses `dbt_expectations`, the rules are easy to swap.
