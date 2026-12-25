"""
Vendor feed parsing and the import service.

One seam, three entry points: UI views, DRF views, and tests all call
`import_feed`. Row order never decides an outcome but grouping, validation,
and timestamp comparison do.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Mapping

from django.db import transaction

from catalog.models import ImportRun, Product, RecordOutcome, Vendor

REQUIRED_COLUMNS = ["vendor_code", "vendor_sku", "name", "quantity", "updated_at"]
MAX_ROWS = 5000
SAMPLE_DATA_DIR = Path(__file__).resolve().parent / "sample_data"
BUNDLED_FEEDS = {
    "bundled_v1": ("Bundled feed v1 (sample)", SAMPLE_DATA_DIR / "feed_v1.csv"),
    "bundled_v2": ("Bundled feed v2 (sample)", SAMPLE_DATA_DIR / "feed_v2.csv"),
}
_INTEGER = re.compile(r"-?\d+")


class FeedError(Exception):
    """A run-level feed problem"""


def parse_feed_csv(text: str) -> list[dict]:
    """Parse CSV text into raw row dicts"""
    try:
        reader = csv.DictReader(io.StringIO(text))
        fieldnames = reader.fieldnames or []
        missing = [c for c in REQUIRED_COLUMNS if c not in fieldnames]
        if missing:
            raise FeedError(
                "Feed is missing required column(s): " + ", ".join(missing)
                + ". Expected columns: " + ", ".join(REQUIRED_COLUMNS) + "."
            )
        rows = [row for row in reader if any((v or "").strip() for v in row.values())]
    except csv.Error as exc:
        raise FeedError(f"Feed could not be read as CSV: {exc}") from exc
    if len(rows) > MAX_ROWS:
        raise FeedError(f"Feed has {len(rows)} rows; the prototype limit is {MAX_ROWS}.")
    return rows


def load_bundled_feed(source: str) -> tuple[str, list[dict]]:
    label, path = BUNDLED_FEEDS[source]
    return label, parse_feed_csv(path.read_text(encoding="utf-8"))


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


@dataclass
class _ParsedRow:
    row_number: int
    vendor_code: str
    vendor_sku: str
    name: str | None = None
    quantity: int | None = None
    updated_at: datetime | None = None
    vendor: Vendor | None = None
    error_code: str = ""
    error_detail: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return not self.error_code


def _parse_row(row_number: int, row: Mapping, vendors: dict[str, Vendor]) -> _ParsedRow:
    vendor_code = _text(row.get("vendor_code"))
    vendor_sku = _text(row.get("vendor_sku"))
    name_raw = _text(row.get("name"))
    quantity_raw = _text(row.get("quantity"))
    updated_raw = _text(row.get("updated_at"))
    parsed = _ParsedRow(
        row_number=row_number,
        vendor_code=vendor_code,
        vendor_sku=vendor_sku,
        name=name_raw or None,
    )

    for field_name, value in (
        ("vendor_code", vendor_code),
        ("vendor_sku", vendor_sku),
        ("name", name_raw),
        ("quantity", quantity_raw),
        ("updated_at", updated_raw),
    ):
        if not value:
            parsed.error_code = "missing_required_field"
            parsed.error_detail = f"{field_name} is required but blank"
            return parsed

    parsed.vendor = vendors.get(vendor_code)
    if parsed.vendor is None:
        parsed.error_code = "unknown_vendor"
        parsed.error_detail = f"vendor_code {vendor_code!r} is not a seeded sample vendor"
        return parsed

    if not _INTEGER.fullmatch(quantity_raw):
        parsed.error_code = "invalid_quantity"
        parsed.error_detail = f"quantity {quantity_raw!r} is not an integer"
        return parsed
    quantity = int(quantity_raw)
    if quantity < 0:
        parsed.error_code = "invalid_quantity"
        parsed.error_detail = f"quantity {quantity_raw} is negative"
        return parsed
    parsed.quantity = quantity

    text = updated_raw[:-1] + "+00:00" if updated_raw.endswith("Z") else updated_raw
    try:
        parsed_ts = datetime.fromisoformat(text)
    except ValueError:
        parsed.error_code = "invalid_timestamp"
        parsed.error_detail = f"updated_at {updated_raw!r} cannot be read as ISO 8601"
        return parsed
    if parsed_ts.tzinfo is None:
        parsed.error_code = "invalid_timestamp"
        parsed.error_detail = (
            f"updated_at {updated_raw!r} has no UTC offset; no timezone is assumed"
        )
        return parsed
    parsed.updated_at = parsed_ts
    return parsed


def _snapshot(product: Product | None) -> tuple[str | None, int | None, datetime | None]:
    if product is None:
        return None, None, None
    return product.name, product.quantity, product.updated_at


def _find_product(parsed: _ParsedRow) -> Product | None:
    if parsed.vendor is None or not parsed.vendor_sku:
        return None
    return Product.objects.filter(vendor=parsed.vendor, vendor_sku=parsed.vendor_sku).first()


@transaction.atomic
def import_feed(*, source: str, rows: list[Mapping]) -> ImportRun:
    """Apply a parsed feed atomically and record one outcome per row."""
    if len(rows) > MAX_ROWS:
        raise FeedError(f"Feed has {len(rows)} rows; the prototype limit is {MAX_ROWS}.")

    vendors = {v.code: v for v in Vendor.objects.all()}
    parsed_rows = [_parse_row(i, row, vendors) for i, row in enumerate(rows, start=1)]
    run = ImportRun.objects.create(source=source, total_rows=len(rows))

    # Group valid rows by vendor product: differing rows conflict as a set.
    groups: dict[tuple[str, str], list[_ParsedRow]] = {}
    for parsed in parsed_rows:
        if parsed.valid:
            groups.setdefault((parsed.vendor_code, parsed.vendor_sku), []).append(parsed)

    candidates: list[_ParsedRow] = []
    duplicate_extras: dict[int, _ParsedRow] = {}
    conflict_rows: set[int] = set()
    for group in groups.values():
        signatures = {(p.name, p.quantity, p.updated_at) for p in group}
        if len(group) > 1 and len(signatures) > 1:
            conflict_rows.update(p.row_number for p in group)
            continue
        candidates.append(group[0])
        for extra in group[1:]:
            duplicate_extras[extra.row_number] = group[0]

    decisions: dict[int, dict] = {}
    group_prior: dict[tuple[str, str], tuple] = {}
    for parsed in sorted(candidates, key=lambda p: p.row_number):
        product = _find_product(parsed)
        prior = _snapshot(product)
        group_prior[(parsed.vendor_code, parsed.vendor_sku)] = prior
        if product is None:
            product = Product.objects.create(
                vendor=parsed.vendor,
                vendor_sku=parsed.vendor_sku,
                name=parsed.name,
                quantity=parsed.quantity,
                updated_at=parsed.updated_at,
            )
            decisions[parsed.row_number] = {
                "outcome": RecordOutcome.Outcome.CREATED,
                "reason_code": "",
                "reason_detail": "",
                "product": product,
                "prior": prior,
            }
        elif product.updated_at is not None and parsed.updated_at < product.updated_at:
            decisions[parsed.row_number] = {
                "outcome": RecordOutcome.Outcome.UNCHANGED,
                "reason_code": "stale_update_ignored",
                "reason_detail": "row timestamp is older than the current product timestamp; ignored",
                "product": product,
                "prior": prior,
            }
        elif product.updated_at is not None and parsed.updated_at == product.updated_at:
            if parsed.name == product.name and parsed.quantity == product.quantity:
                decisions[parsed.row_number] = {
                    "outcome": RecordOutcome.Outcome.UNCHANGED,
                    "reason_code": "identical_current",
                    "reason_detail": "name, quantity, and timestamp already match the current product",
                    "product": product,
                    "prior": prior,
                }
            else:
                decisions[parsed.row_number] = {
                    "outcome": RecordOutcome.Outcome.CONFLICT,
                    "reason_code": "equal_timestamp_conflict",
                    "reason_detail": (
                        "row timestamp equals the current timestamp but name or quantity "
                        "differs; nothing applied"
                    ),
                    "product": product,
                    "prior": prior,
                }
        else:
            product.name = parsed.name
            product.quantity = parsed.quantity
            product.updated_at = parsed.updated_at
            product.save(update_fields=["name", "quantity", "updated_at"])
            decisions[parsed.row_number] = {
                "outcome": RecordOutcome.Outcome.UPDATED,
                "reason_code": "",
                "reason_detail": "newer timestamp applied",
                "product": product,
                "prior": prior,
            }

    outcomes: list[RecordOutcome] = []
    for parsed in parsed_rows:
        if not parsed.valid:
            product = _find_product(parsed)
            outcomes.append(
                RecordOutcome(
                    run=run,
                    row_number=parsed.row_number,
                    vendor_code=parsed.vendor_code,
                    vendor_sku=parsed.vendor_sku,
                    product=product,
                    outcome=RecordOutcome.Outcome.REJECTED,
                    reason_code=parsed.error_code,
                    reason_detail=parsed.error_detail,
                    prior_name=_snapshot(product)[0],
                    prior_quantity=_snapshot(product)[1],
                    prior_updated_at=_snapshot(product)[2],
                    imported_name=parsed.name,
                    imported_quantity=parsed.quantity,
                    imported_updated_at=parsed.updated_at,
                )
            )
        elif parsed.row_number in conflict_rows:
            product = _find_product(parsed)
            prior = _snapshot(product)
            outcomes.append(
                RecordOutcome(
                    run=run,
                    row_number=parsed.row_number,
                    vendor_code=parsed.vendor_code,
                    vendor_sku=parsed.vendor_sku,
                    product=product,
                    outcome=RecordOutcome.Outcome.CONFLICT,
                    reason_code="conflicting_duplicate",
                    reason_detail=(
                        "same vendor product appears more than once in this feed with "
                        "differing name, quantity, or timestamp; nothing applied"
                    ),
                    prior_name=prior[0],
                    prior_quantity=prior[1],
                    prior_updated_at=prior[2],
                    imported_name=parsed.name,
                    imported_quantity=parsed.quantity,
                    imported_updated_at=parsed.updated_at,
                )
            )
        elif parsed.row_number in duplicate_extras:
            product = _find_product(parsed)
            prior = group_prior.get((parsed.vendor_code, parsed.vendor_sku), _snapshot(product))
            outcomes.append(
                RecordOutcome(
                    run=run,
                    row_number=parsed.row_number,
                    vendor_code=parsed.vendor_code,
                    vendor_sku=parsed.vendor_sku,
                    product=product,
                    outcome=RecordOutcome.Outcome.UNCHANGED,
                    reason_code="duplicate_identical_row",
                    reason_detail="identical duplicate row in this feed; first row evaluated",
                    prior_name=prior[0],
                    prior_quantity=prior[1],
                    prior_updated_at=prior[2],
                    imported_name=parsed.name,
                    imported_quantity=parsed.quantity,
                    imported_updated_at=parsed.updated_at,
                )
            )
        else:
            decision = decisions[parsed.row_number]
            prior = decision["prior"]
            outcomes.append(
                RecordOutcome(
                    run=run,
                    row_number=parsed.row_number,
                    vendor_code=parsed.vendor_code,
                    vendor_sku=parsed.vendor_sku,
                    product=decision["product"],
                    outcome=decision["outcome"],
                    reason_code=decision["reason_code"],
                    reason_detail=decision["reason_detail"],
                    prior_name=prior[0],
                    prior_quantity=prior[1],
                    prior_updated_at=prior[2],
                    imported_name=parsed.name,
                    imported_quantity=parsed.quantity,
                    imported_updated_at=parsed.updated_at,
                )
            )

    RecordOutcome.objects.bulk_create(outcomes)
    return run


def import_feed_text(*, source: str, text: str) -> ImportRun:
    return import_feed(source=source, rows=parse_feed_csv(text))
