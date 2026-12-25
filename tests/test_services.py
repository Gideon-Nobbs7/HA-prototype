"""Import service behaviour, AC1-AC8 and AC12 from SPEC.md."""

import pytest

from catalog.freshness import freshness_for, sample_clock
from catalog.models import Product, RecordOutcome
from catalog.services import FeedError, import_feed, parse_feed_csv
from tests.conftest import import_bundled

pytestmark = pytest.mark.django_db


def _by_row(run):
    return {o.row_number: o for o in run.outcomes.all()}


def test_ac1_first_v1_import_counts_and_vendor_scoping(run_v1):
    """AC1: created 6, unchanged 1, rejected 5, conflict 2."""
    counts = run_v1.outcome_counts()
    assert counts["created"] == 6
    assert counts["updated"] == 0
    assert counts["unchanged"] == 1
    assert counts["rejected"] == 5
    assert counts["conflict"] == 2
    assert counts["accepted"] == 6
    assert Product.objects.filter(vendor_sku="NB-100").count() == 2
    assert Product.objects.get(vendor_sku="NB-200").quantity == 0
    assert Product.objects.count() == 7


def test_ac2_rejected_rows_carry_reason_codes(run_v1):
    """AC2: each invalid row is rejected with a specific reason."""
    rows = _by_row(run_v1)
    assert rows[5].outcome == RecordOutcome.Outcome.REJECTED
    assert rows[5].reason_code == "missing_required_field"
    assert rows[6].reason_code == "invalid_quantity"
    assert rows[7].reason_code == "invalid_quantity"
    assert rows[8].reason_code == "invalid_timestamp"
    assert rows[9].reason_code == "invalid_timestamp"
    assert "no UTC offset" in rows[9].reason_detail


def test_ac3_conflicting_duplicates_apply_nothing(run_v1):
    """AC3: NB-600 rows conflict and no such product exists."""
    rows = _by_row(run_v1)
    assert rows[11].outcome == RecordOutcome.Outcome.CONFLICT
    assert rows[12].outcome == RecordOutcome.Outcome.CONFLICT
    assert rows[11].reason_code == "conflicting_duplicate"
    assert not Product.objects.filter(vendor_sku="NB-600").exists()


def test_ac4_identical_duplicate_is_unchanged(run_v1):
    """AC4: the identical NB-100 duplicate is unchanged, not a conflict."""
    rows = _by_row(run_v1)
    assert rows[4].outcome == RecordOutcome.Outcome.UNCHANGED
    assert rows[4].reason_code == "duplicate_identical_row"


def _snapshot():
    return list(
        Product.objects.order_by("vendor__code", "vendor_sku").values_list(
            "vendor__code", "vendor_sku", "name", "quantity", "updated_at"
        )
    )


def test_ac5_rerunning_v1_is_idempotent(run_v1):
    """AC5: rerun reports unchanged and leaves the catalog identical."""
    before = _snapshot()
    rerun = import_bundled("bundled_v1")
    counts = rerun.outcome_counts()
    assert counts["created"] == 0
    assert counts["updated"] == 0
    assert counts["unchanged"] == 7
    assert counts["rejected"] == 5
    assert counts["conflict"] == 2
    assert _snapshot() == before


def test_ac6_v2_updates_and_stale_row_ignored(run_v1):
    """AC6: v2 applies newer rows, and ignores the older NB-700 row."""
    run_v2 = import_bundled("bundled_v2")
    counts = run_v2.outcome_counts()
    assert counts["created"] == 1
    assert counts["updated"] == 3
    assert counts["unchanged"] == 2
    assert counts["rejected"] == 0
    assert counts["conflict"] == 0

    nb100 = Product.objects.get(vendor__code="NORTHWIND", vendor_sku="NB-100")
    assert nb100.quantity == 9
    outcome = run_v2.outcomes.get(vendor_sku="NB-100")
    assert outcome.prior_quantity == 12
    assert outcome.imported_quantity == 9

    nb700 = Product.objects.get(vendor__code="NORTHWIND", vendor_sku="NB-700")
    assert nb700.quantity == 9

    nb200 = Product.objects.get(vendor__code="NORTHWIND", vendor_sku="NB-200")
    assert nb200.name == "Walnut Sideboard Deluxe"
    assert Product.objects.count() == 8


def test_ac7_freshness_states_after_v1(run_v1):
    """AC7: LW-400 stale, seeded legacy missing, NB-100 current."""
    clock = sample_clock()
    assert clock is not None and str(clock.date()) == "2025-03-14"
    stale = Product.objects.get(vendor_sku="LW-400")
    assert freshness_for(stale, clock) == "stale"
    legacy = Product.objects.get(vendor_sku="LW-LEGACY-01")
    assert freshness_for(legacy, clock) == "missing"
    current = Product.objects.get(vendor__code="NORTHWIND", vendor_sku="NB-100")
    assert freshness_for(current, clock) == "current"


def test_ac8_v2_repairs_seeded_legacy_timestamp(run_v1):
    """AC8: seeded product goes from missing timestamp to current."""
    import_bundled("bundled_v2")
    legacy = Product.objects.get(vendor_sku="LW-LEGACY-01")
    assert legacy.quantity == 2
    assert legacy.updated_at is not None
    assert freshness_for(legacy, sample_clock()) == "current"


def test_ac12_equal_timestamp_conflict_and_unknown_vendor(seeded):
    """AC12: equal-timestamp differing quantity conflicts and bad vendor rejected."""
    base_row = {
        "vendor_code": "NORTHWIND",
        "vendor_sku": "NB-900",
        "name": "Equal Timestamp Chair",
        "quantity": "5",
        "updated_at": "2025-03-10T09:00:00+01:00",
    }
    import_feed(source="test", rows=[base_row])
    conflicting = dict(base_row, quantity="7")
    run = import_feed(source="test", rows=[conflicting])
    outcome = run.outcomes.get()
    assert outcome.outcome == RecordOutcome.Outcome.CONFLICT
    assert outcome.reason_code == "equal_timestamp_conflict"
    assert Product.objects.get(vendor_sku="NB-900").quantity == 5

    unknown = dict(base_row, vendor_code="NOPE", vendor_sku="XX-1")
    run = import_feed(source="test", rows=[unknown])
    outcome = run.outcomes.get()
    assert outcome.outcome == RecordOutcome.Outcome.REJECTED
    assert outcome.reason_code == "unknown_vendor"


def test_ac11_service_level_feed_limits(seeded):
    """AC11 (service): missing columns and oversize feeds are run-level errors."""
    with pytest.raises(FeedError, match="missing required column"):
        parse_feed_csv("vendor_code,vendor_sku\nNORTHWIND,NB-1\n")
    big = "vendor_code,vendor_sku,name,quantity,updated_at\n" + (
        "NORTHWIND,NB-1,Item,1,2025-03-10T09:00:00+01:00\n" * 5001
    )
    with pytest.raises(FeedError, match="5000"):
        parse_feed_csv(big)
    assert Product.objects.filter(vendor_sku="NB-1").exists() is False
