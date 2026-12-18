# Contradictions the rewrite found inside the current skills

Checked on 2026-12-18. Apply resolutions to proposal/skills only after the eval batch finishes.

## Resolved against the SDKs

1. backend-sdks.md:596 and :625 (fixed in proposal/skills after the batch). `PGFetchLink(version, link_id)`, `PGCancelLink(version, link_id)`,
   `PGCustomerFetchInstrument/DeleteInstrument(version, ...)` are wrong. Node cashfree-pg 6.0.6
   (dist/api.d.ts:13792, :13816, :14426, :14439) and Go cashfree-pg/v6 v6.0.10 take no version:
   `PGFetchLink(link_id, x_request_id?, x_idempotency_key?, options?)`,
   `PGCustomerDeleteInstrument(customer_id, instrument_id, ...)`. The current skills carry the bug.

## Partly checked

2. payouts.md:103. Both package sets exist and both look stale: npm `cashfree-sdk` 0.1.1 (2022-04-12),
   npm `cashfree-payout` 0.0.14 (2024-03-13); PyPI `cashfree_sdk` 0.1.3, `cashfree_payout` 0.0.13.
   `cashfree-payout` is the newer one. Needs Cashfree to say which an agent should install.

## Not checked (need Cashfree docs or the live API)

3. backend-sdks.md:668 Java `PGCreateOrder("2026-01-01", request, ..., x-signature)` vs `PGCreateOrder(request, null, null, null)`.
   Java SDK not available locally; by analogy with Node and Go the version-less form is likely right.
4. easy-split.md:141 PENDING vendor assignable vs `vendor_not_active` for PENDING.
5. easy-split.md:388 new vendor_id vs PATCH for bank details.
6. cross-border.md:153, :208 `invoice_number`/`importer_address` vs `imports_invoice_number`/`importer_address_line`.
7. offers.md:114 `max_allowed` per-transaction vs lifetime.
8. auto-collect.md:111 alphanumeric-only id vs examples with underscores. auto-collect.md:439 sandbox deactivation.
9. token-vault.md:427 repeat DELETE 404 vs 409 `instrument_already_deleted`.
10. secure-id.md:317 `E_SIGN_VERIFICATION_SUCCESS` vs `ESIGN_VERIFICATION_SUCCESS`. secure-id.md:535 Video KYC init class.
11. bbps-cou.md:40 AGT channel sandbox id; :609 x-api-version 2025-01-01 in the bbps PG order; :1020 `assigned` value.
