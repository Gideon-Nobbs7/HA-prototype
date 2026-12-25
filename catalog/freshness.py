"""Freshness against the Sample Clock (see CONTEXT.md)."""

from __future__ import annotations
from datetime import datetime, timedelta
from django.db.models import Max
from catalog.models import Product

STALE_AFTER = timedelta(days=7)
STALE_THRESHOLD_LABEL = "older than 7 days (prototype assumption — not a HedgeApple policy)"


def sample_clock() -> datetime | None:
    return Product.objects.aggregate(value=Max("updated_at"))["value"]


def freshness_for(product: Product, clock: datetime | None) -> str:
    if product.updated_at is None:
        return "missing"
    if clock is not None and clock - product.updated_at > STALE_AFTER:
        return "stale"
    return "current"
