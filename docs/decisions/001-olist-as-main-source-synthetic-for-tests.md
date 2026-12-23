## Decision 001: Olist dataset as the main source, synthetic data for tests
**Status:** approved (2026-12-21)

**Context:** the portfolio calls for public data; the README numbers must be real; CI must not depend on an external download that needs credentials.

**Decision:** Olist (public, real, with real defects) for the demo run and the Results; a synthetic generator with the same schema and a ground-truth file for tests and CI.

**Alternatives:** (a) synthetic only: rejected, "toy data" is less convincing to a client; (b) Olist only: rejected, without a ground truth there is no way to measure whether the quarantine is right, and CI would depend on Kaggle.

**Consequences:** the generator must be kept in sync with the schema; the README cites the Olist license and attribution.
