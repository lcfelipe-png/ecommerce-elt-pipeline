## Decision 011: The raw layer keeps everything as text; types, decimals and dates are handled in dbt
**Status:** approved (2026-12-21)

**Context:** the plan asks for a loader that accepts decimal commas and Brazilian dates. In ELT, converting at load time hides the original value and spreads business rules between Python and SQL.

**Decision:** the loader only handles what prevents reading the file (encoding, delimiter, number of fields) and writes each value as text, exactly as received (an empty field becomes NULL). Type conversion, decimal commas and Brazilian dates are handled in dbt staging (step E3), where each failed conversion becomes a rule with a reason.

**Alternatives:** converting types in Python during the load: rejected, the original value is lost, the rule lives outside dbt, and a row with "12,50" would be rejected at load instead of going to quarantine with a business reason.

**Consequences:** `raw._rejected` only receives structurally unreadable rows; content problems show up in quarantine (E4). The raw layer can be compared value by value with the source.
