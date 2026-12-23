## Decision 005: Simulated daily batches with an idempotent load
**Status:** approved (2026-12-21)

**Context:** Olist is static, but a real pipeline receives data in batches and sometimes reprocesses them.

**Decision:** split the source by purchase date; each batch has a `_load_id` and a file hash; reloading a batch replaces it (delete + insert) instead of duplicating it; incremental facts.

**Alternatives:** full load on every run: rejected, it shows neither incremental loading nor idempotency, which is what freelance clients ask for.

**Consequences:** more tests (reprocessing, batch order); proves "running in batches = running everything".
