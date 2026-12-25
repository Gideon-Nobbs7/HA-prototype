# HedgeApple vendor import prototype

An illustrative prototype of importing manufacturer product and stock
records into a sample catalog, for the Back-end Developer (Python/Django)
application. All data is synthetic and labelled as sample data.

## Language

**Vendor**:
A fictional manufacturer or supplier whose products arrive in a Vendor
Feed. Never a real HedgeApple supplier.
_Avoid_: supplier (in UI copy), manufacturer partner

**Vendor Feed**:
A CSV file of product and stock records from one Vendor, submitted or
selected for import.
_Avoid_: upload, file, import file

**Import Run**:
One processing of a Vendor Feed, recorded with its summary counts and
record-level outcomes.
_Avoid_: import, upload job

**Product**:
The stable catalog record a Vendor's product identifier maps to. The same
identifier from the same Vendor always maps to the same Product.
_Avoid_: SKU record, item, listing

**Sample Catalog**:
The Product set built by Import Runs in this prototype. Illustrative
state only, never HedgeApple's real catalog.
_Avoid_: catalog (unqualified, in prototype copy)

**Accepted**:
A feed record that was applied to the Sample Catalog, either creating a
Product or updating one.
_Avoid_: imported (unqualified)

**Unchanged**:
A valid feed record that left the Product exactly as it was, because the
values already matched or the record was older than the current state.
_Avoid_: skipped, no-op (in UI copy)

**Rejected Record**:
A feed record excluded for failing validation, retained with the reason.
_Avoid_: failed row, dropped record

**Conflict**:
Feed records for the same Vendor product that disagree with each other
or with the current state at the same timestamp. Flagged for review;
none of the conflicting values is applied.
_Avoid_: duplicate (unqualified)

**Freshness**:
How old a Product's update timestamp is against the Sample Clock.
A Product is Stale when that age passes the stated prototype threshold,
and Missing when it has no timestamp at all.
_Avoid_: aging, expiry (for the state itself)

**Sample Clock**:
The newest update timestamp in the Sample Catalog, shown in the
interface as the moment the sample data is current as of.
_Avoid_: today, now

**Reconciliation**:
The per-record comparison of prior and imported quantity and timestamp
for a Product, with its outcome and any error reason.
_Avoid_: diff report (in UI copy)
