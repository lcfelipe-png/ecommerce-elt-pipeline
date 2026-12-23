## Decision 010: SHA-256 checksums versioned in the repo instead of an HMAC-signed receipt
**Status:** approved (2026-12-21)

**Context:** the author's earlier project signed a download receipt with HMAC and a local key (`BATCH_SIGNING_KEY`). Step E1 only asks for "download with checksum".

**Decision:** the SHA-256 list of the 9 files is versioned in `src/ecommerce_elt/sources/olist_sha256.json`; `make data-olist` copies or downloads and checks each file (ok, missing, mismatch), and exits with an error if any does not match.

**Alternatives:** an HMAC-signed receipt: rejected, it needs one more secret in `.env` and only protects against someone changing the receipt on the same machine; for public data, a known, versioned hash already proves the file is the original.

**Consequences:** if Kaggle publishes a new version of Olist, the check fails on purpose and the list must be updated in a commit (with the reason).
