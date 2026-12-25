# Spec: vendor feed import and reconciliation prototype

## Problem statement

If incoming vendor records are inconsistent, stale, or silently rejected, the catalog may not reflect current availability, and a product data specialist has no clear way to identify and resolve import problems.
This prototype shows validated, idempotent vendor ingestion with traceable outcomes and reconciliation, on synthetic data only.

## Solution

A Django + DRF application with a server-rendered UI and a JSON API over one import service. A reviewer seeds two fictional vendors and one legacy product, imports a bundled CSV feed, reruns it to confirm idempotency,
then imports an update feed and inspects before/after reconciliation per record. Freshness is judged against the Sample Clock, labelled as  a prototype assumption.

## User stories

1. As a product data specialist, I want to select or upload a sample vendor feed, so that I can bring manufacturer stock updates in.
2. As a product data specialist, I want every row classified with a reason when it fails, so that I can fix the feed, not guess.
3. As a backend developer, I want repeated imports to be idempotent, so that rerunning a feed cannot duplicate products.
4. As a product data specialist, I want conflicting duplicate rows flagged with nothing applied, so that row order never decides stock.
5. As a product data specialist, I want stale and missing inventory timestamps visible, so that I know what freshness to trust.
6. As a backend developer, I want prior and imported values preserved per record, so that reconciliation survives later imports.
7. As a reviewer, I want every number scoped as sample data, so that prototype output is never mistaken for HedgeApple metrics.

## Implementation decisions

- Stack: Python 3.12, Django 6.0.6, DRF 3.18.3, PostgreSQL in Docker
  Compose (canonical reviewer path), SQLite via `DATABASE_URL` fallback.
  Settings parse `DATABASE_URL`; no credentials in code.
- One app (`catalog`) owns models, the import service, API views, UI
  views, templates, and a `seed_demo` management command. The service is
  the single seam used by UI, API, and tests.
- Models: `Vendor(code unique, name)`; `Product(vendor, vendor_sku, name, quantity >= 0, updated_at nullable, recorded_at)` unique on
  (vendor, vendor_sku); `ImportRun(source, counts, created_at)`;
  `RecordOutcome(run, row_number, vendor_code, vendor_sku, product, outcome, reason_code, reason_detail, prior/imported name, quantity, updated_at snapshots)`.
- CSV schema: `vendor_code,vendor_sku,name,quantity,updated_at`. Required columns enforced at run level; blank lines ignored; missing columns or over 5,000 rows rejects the whole run applying nothing.
- Validation per row, first failure wins, in this order: missing required field (`missing_required_field`) → unknown vendor (`unknown_vendor`) → quantity must be an integer ≥ 0 (`invalid_quantity`) → timestamp
  must parse as ISO 8601 with offset or Z (`invalid_timestamp`; naive timestamps rejected, never assumed a zone).
- Intra-feed grouping by (vendor_code, vendor_sku) over valid rows: differing signatures → every row `conflict` (`conflicting_duplicate`), nothing applied; identical signatures → first row evaluated, extras
  `unchanged` (`duplicate_identical_row`).
- Apply semantics against current Product, by source timestamp: newer (or current timestamp null) → apply name/quantity/timestamp, outcome `updated`; no product → `created`; equal timestamp with equal
  name+quantity → `unchanged` (`identical_current`); equal timestamp with differing name or quantity → `conflict` (`equal_timestamp_conflict`); older timestamp → `unchanged` (`stale_update_ignored`). All inside one transaction per run.
- Outcomes: `created, updated, unchanged, rejected, conflict`. Summary Accepted = created + updated, shown with the breakdown.
- Freshness is derived, never stored: Sample Clock = max Product `updated_at`; age > 7 days = Stale; null timestamp = Missing; else Current. UI labels the 7-day threshold a prototype assumption.
- Seed: vendors `NORTHWIND` (Northwind Furnishings) and `LAKEWOOD` (Lakewood Home Goods), both fictional; plus seeded Product LAKEWOOD/`LW-LEGACY-01`, quantity 3, `updated_at` null.
- UI: import page (bundled select or upload, assumed mapping shown), import result (summary + outcome table with outcome filter), catalog (search + vendor/freshness filters, freshness badges), product reconciliation timeline, run CSV export. Text wordmark, no hotlinked logo image. DESIGN colours and fonts with system fallbacks.
- API: `POST /api/imports/` (bundled source or multipart file), `GET /api/imports/{id}/` (summary + outcomes), `GET /api/products/` (q, vendor_code, freshness filters), `GET /api/products/{id}/` (detail + reconciliation), `GET /api/imports/{id}/export.csv.` Run-level feed errors return 400 with a detail message.
- No auth. The prototype is labelled as local/sample throughout.

## Sample feeds and hand-derived counts

Feed v1 (14 rows) — first import from empty catalog plus seed:
created NORTHWIND/NB-100 (12 @ 2025-03-10), LAKEWOOD/NB-100 (4), NORTHWIND/NB-200 (0), LAKEWOOD/LW-400 (2 @ 2025-02-01), LAKEWOOD/LW-500 (7 @ 2025-03-13), NORTHWIND/NB-700 (9 @ 2025-03-14); unchanged: identical duplicate of NB-100 row; rejected: missing SKU, quantity −3, quantity `twelve`, timestamp `not-a-date`, naive timestamp; conflict: two NORTHWIND/NB-600 rows (8 vs 3).
Expected v1: created 6, updated 0, unchanged 1, rejected 5, conflict 2. Catalog after v1: 7 products (incl. seeded). Sample Clock 2025-03-14T09:00+01:00; LW-400 Stale, seeded Legacy Missing, rest Current.

Rerun of v1: created 0, updated 0, unchanged 7, rejected 5, conflict 2.
Product set and quantities identical to after first run.

Feed v2 (6 rows) after v1:
updated NORTHWIND/NB-100 quantity 12→9 @ 2025-03-15;
updated NORTHWIND/NB-200 renamed @ 2025-03-15;
unchanged LAKEWOOD/LW-500 identical;
unchanged NORTHWIND/NB-700 older-timestamp row (quantity 1 ignored);
created LAKEWOOD/LW-600 @ 2025-03-15;
updated LAKEWOOD/LW-LEGACY-01 quantity 3→2, timestamp null→2025-03-15.
Expected v2: created 1, updated 3, unchanged 2, rejected 0, conflict 0.
Catalog after v2: 8 products. NB-600 must never exist.

## Testing decisions

Test at the service seam per rule, plus API and UI tests at their public
entry points. Expected counts above are derived by hand from the rows.

- AC1: v1 first import yields created 6 / unchanged 1 / rejected 5 / conflict 2; same SKU at both vendors creates two Products; zero quantity product exists with quantity 0.
- AC2: the five rejected v1 rows carry reason codes for missing field, invalid quantity (×2), and invalid timestamp (×2, one naive).
- AC3: conflicting NB-600 rows are both `conflict`; no NB-600 Product.
- AC4: identical duplicate row is `unchanged` with reason `duplicate_identical_row`.
- AC5: rerunning v1 yields unchanged 7 / created 0 / updated 0 and an identical product snapshot (id, sku, quantity, timestamp) before/after.
- AC6: v2 yields created 1 / updated 3 / unchanged 2; NB-100 quantity 9 with reconciliation prior 12; NB-700 quantity still 9 despite the older quantity-1 row; NB-200 carries the new name.
- AC7: after v1, freshness: LW-400 Stale, seeded legacy Missing, NB-100 Current; UI and API expose the 7-day threshold labelled as a prototype assumption, not a HedgeApple policy.
- AC8: v2 updates the seeded legacy product (prior timestamp null, quantity 3→2), it then reports Current.
- AC9: API POST bundled v1 returns 201 with summary counts; product list filters by q and vendor_code and freshness; import detail lists outcomes; export CSV contains prior/current columns and the conflict
  rows with reasons.
- AC10: UI pages (import, result, catalog, product) return 200, show the sample-data labelling, and catalog search/filter narrows results.
- AC11: uploading a valid CSV through UI and API creates a run a CSV missing a required column is rejected at run level (400 / form error) and applies nothing; over 5,000 rows likewise.
- AC12: service-level: equal-timestamp differing-quantity row against an existing product is `conflict` and changes nothing; unknown vendor_code row is `rejected` with `unknown_vendor`.

Commands: `python -m pytest -q` (SQLite test DB), `python -m harness`
is not used here; the app runs via `manage.py runserver` or Docker.

## Out of scope

- Real HedgeApple vendors, catalog, checkout, accounts, or metrics.
- Delivery prediction, shipping-delay fixes, purchasing automation.
- AI inference of missing product facts.
- Auth, pagination beyond defaults, background jobs, webhooks.
- 

## Further notes

- Vendor and product names in samples are invented for this prototype.
- The seeded legacy product is the only Product created outside an Import Run, and is labelled as seeded sample state.
- Freshness threshold (7 days, Sample Clock) is an explicit prototype assumption to confirm against real vendor cadence before any reuse.
